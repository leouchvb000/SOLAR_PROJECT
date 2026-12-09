"""Train the fault classifier.
  python train_model.py                       # public dataset only
  python train_model.py --own my_readings.csv # public dataset + your own labelled ESP32 readings
Own file = export of the Supabase `readings` table (or local.db) with columns
voltage,current,irradiance,temperature,label  (label = one of the 8 fault names, set while logging).
Own rows are weighted x3 because they come from the real panel and sensors."""
import argparse, joblib, numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
from pvml import make_features, severity_features, severity_from_loss, loss_pct, MIN_G

ap = argparse.ArgumentParser()
ap.add_argument("--public", default="Solar_Panel_ML_Readings.csv")
ap.add_argument("--own")
a = ap.parse_args()

pub = pd.read_csv(a.public)
X = [make_features(pub.V, pub.I, pub.G, pub.Temperature)]
y = [pub["Fault Type"].values]
w = [np.ones(len(pub))]
if a.own:
    own = pd.read_csv(a.own).dropna(subset=["label"])
    own = own[own.label.str.strip() != ""]
    X.append(make_features(own.voltage, own.current, own.irradiance, own.temperature))
    y.append(own.label.str.strip().values)
    w.append(np.full(len(own), 3.0))
    print(f"own rows used: {len(own)}")
X, y, w = np.vstack(X), np.concatenate(y), np.concatenate(w)
names, counts = np.unique(y, return_counts=True)
print("Rows per fault class:", dict(zip(names, counts.tolist())))
for n_, c_ in zip(names, counts):
    if c_ < 2: print(f"  ! '{n_}' has only {c_} row: dropped (need at least 2, ideally 100+)")
    elif c_ < 30: print(f"  ! '{n_}' has only {c_} rows: the model will be unreliable for it (aim for 100+)")
keep = np.isin(y, names[counts >= 2])
X, y, w = X[keep], y[keep], w[keep]
Xtr, Xte, ytr, yte, wtr, _ = train_test_split(X, y, w, test_size=0.2, random_state=0, stratify=y)
rf = RandomForestClassifier(n_estimators=200, min_samples_leaf=3, random_state=0, n_jobs=-1)
rf.fit(Xtr, ytr, sample_weight=wtr)
print(classification_report(yte, rf.predict(Xte)))
rf.fit(X, y, sample_weight=w)
joblib.dump(rf, "model.joblib", compress=3)
print("saved model.joblib")

# ---------- severity model ----------
# Labels: your own `severity` column if present, otherwise the power-shortfall rule
# (<15% Normal, 15-35% Low, 35-70% Moderate, >70% Critical). With no real severity labels the model
# learns that rule from raw readings; add a `severity` column to your own CSV to teach it real judgements.
def sev_rows(V, I, G, T, fault, given=None):   # given: your own severity labels (blank = use the rule)
    V, I, G, T = (np.asarray(a, float) for a in (V, I, G, T))
    lab = np.array([severity_from_loss(l, f) for l, f in zip(loss_pct(V, I, G, T), fault)])
    if given is not None:
        g = pd.Series(given).fillna("").astype(str).str.strip().values
        lab = np.where(g != "", g, lab)
    keep = G >= MIN_G                     # dark readings are never classified
    return severity_features(V, I, G, T)[keep], lab[keep]

SX, SY = [], []
a_, b_ = sev_rows(pub.V, pub.I, pub.G, pub.Temperature, pub["Fault Type"].values,
                  pub["Severity"].values if "Severity" in pub.columns else None); SX.append(a_); SY.append(b_)
if a.own:
    a_, b_ = sev_rows(own.voltage, own.current, own.irradiance, own.temperature, own.label.values,
                      own["severity"].values if "severity" in own.columns else None)
    SX.append(a_); SY.append(b_)
SX, SY = np.vstack(SX), np.concatenate(SY)
sxtr, sxte, sytr, syte = train_test_split(SX, SY, test_size=0.2, random_state=0, stratify=SY)
sev = RandomForestClassifier(n_estimators=200, min_samples_leaf=3, random_state=0, n_jobs=-1).fit(sxtr, sytr)
print("SEVERITY MODEL"); print(classification_report(syte, sev.predict(sxte)))
sev.fit(SX, SY)
joblib.dump(sev, "severity_model.joblib", compress=3)
print("saved severity_model.joblib")
