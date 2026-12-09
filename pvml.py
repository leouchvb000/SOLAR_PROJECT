"""Shared ML logic: features, prediction, severity."""
import json, os
import numpy as np

PMAX, VOC, ISC, GAMMA = 10.0, 21.98, 0.58, -0.0034   # MxP32c10 label values
FEATURES = ["V", "I", "G", "T", "P", "VR", "IR", "PR"]


def make_features(V, I, G, T):
    V, I, G, T = (np.asarray(a, dtype=float) for a in (V, I, G, T))
    P = V * I
    p_exp = PMAX * (G / 1000) * (1 + GAMMA * (T - 25))
    PR = P / np.maximum(p_exp, 0.05)
    VR = V / VOC
    IR = I / np.maximum(ISC * G / 1000, 0.01)
    return np.c_[V, I, G, T, P, VR, IR, PR]


def advice(fault):
    return ACTIONS.get(fault, DEFAULT_ACTION)


def expected_power(G, T):
    return max(PMAX * (G / 1000) * (1 + GAMMA * (T - 25)), 0.0)


RANK = {"Unknown": -1, "Normal": 0, "Low": 1, "Moderate": 2, "Critical": 3}
MIN_G = 50.0   # below this (night / heavy cloud) the panel makes no useful power: do not classify


def severity_from_loss(loss_pct, fault):
    if loss_pct < 15:
        return "Normal"
    if loss_pct < 35:
        return "Normal" if fault == "No Fault" else "Low"
    if loss_pct < 70:
        return "Moderate"
    return "Critical"


ACTIONS = {
    "No Fault": "Panel operating normally.",
    "Dust": "Clean the panel surface.",
    "Degradation": "Compare with baseline; plan replacement if output keeps dropping.",
    "Hotspot": "Inspect cells for cracks or shading; check bypass diodes soon.",
    "PID": "Check grounding and string voltage; PID needs a professional.",
    "Partial Shading": "Remove the shading source (trees, dirt, objects).",
    "Open Circuit": "Check wiring, connectors and junction box.",
    "Short Circuit": "Disconnect and inspect wiring and diodes now.",
}

_AF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "actions.json")
if os.path.exists(_AF):                       # your own advice text for new fault classes: {"Fault name": "advice"}
    with open(_AF, encoding="utf-8") as _f:
        ACTIONS.update(json.load(_f))
DEFAULT_ACTION = "Inspect the panel and compare the readings with earlier healthy ones."



def loss_pct(V, I, G, T):
    """Power shortfall vs expected output, in percent (vectorised)."""
    x = make_features(V, I, G, T)
    return np.clip((1 - x[:, 7]) * 100, 0, 100)


def severity_features(V, I, G, T):
    """Inputs for the severity model: raw readings and ratios, WITHOUT the performance-ratio column,
    so the model has to learn the loss behaviour instead of copying the formula."""
    return make_features(V, I, G, T)[:, :7]


def predict(model, V, I, G, T, alert_min="Low", sev_model=None):
    p_exp = expected_power(G, T)
    if G < MIN_G:
        return {"fault": "Insufficient light", "health": "Unknown", "confidence": 0.0, "severity": "Unknown", "severity_confidence": 0.0, "severity_rule": "Unknown",
                "power_loss_pct": 0.0, "power_w": round(V * I, 3), "expected_power_w": round(p_exp, 3),
                "low_light": True, "alert": False, "action": "Too dark to assess the panel.", "probabilities": {}}
    x = make_features([V], [I], [G], [T])
    proba = model.predict_proba(x)[0]
    k = int(np.argmax(proba))
    fault = str(model.classes_[k])
    loss = float(min(max(0.0, 1 - x[0, 7]) * 100, 100))
    sev_rule = severity_from_loss(loss, fault)
    sev, sev_conf = sev_rule, 1.0
    if sev_model is not None:                       # ML severity (falls back to the rule if no model file)
        sp = sev_model.predict_proba(severity_features([V], [I], [G], [T]))[0]
        j = int(np.argmax(sp))
        sev, sev_conf = str(sev_model.classes_[j]), float(sp[j])
    return {
        "fault": fault,
        "health": "Healthy" if fault == "No Fault" else "Faulty",
        "confidence": round(float(proba[k]), 3),
        "severity": sev,
        "severity_confidence": round(sev_conf, 3),
        "severity_rule": sev_rule,
        "power_loss_pct": round(loss, 1),
        "power_w": round(float(x[0, 4]), 3),
        "expected_power_w": round(p_exp, 3),
        "low_light": bool(G < 100),
        "alert": bool(fault != "No Fault" or RANK[sev] >= RANK.get(alert_min, 1)),
        "action": advice(fault),
        "probabilities": {str(c): round(float(p), 3) for c, p in zip(model.classes_, proba)},
    }
