import os, sqlite3, time
from urllib.parse import urlparse
from pathlib import Path
import httpx, joblib
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, model_validator
from pvml import predict, ACTIONS, advice

API_KEY = os.getenv("API_KEY", "change-me")
SB_URL = os.getenv("SUPABASE_URL", "").strip().strip("\"'").rstrip("/")
if SB_URL.endswith("/rest/v1"):
    SB_URL = SB_URL[: -len("/rest/v1")]
SB_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip().strip("\"'")
ALERT_MIN = os.getenv("ALERT_MIN_SEVERITY", "Low")   # alert when a fault is found or severity reaches this level
LUX_PER_WM2 = float(os.getenv("LUX_PER_WM2", "120"))  # sunlight approx; calibrate against a reference cell
model = joblib.load(Path(__file__).parent / "model.joblib")
_sp = Path(__file__).parent / "severity_model.joblib"
sev_model = joblib.load(_sp) if _sp.exists() else None
app = FastAPI(title="PV Fault Detection API")

# ---------- storage: Supabase if configured, else local SQLite for testing ----------
COLS = ["created_at", "device_id", "voltage", "current", "irradiance", "temperature",
        "fault", "health", "confidence", "severity", "power_loss_pct", "power_w", "expected_power_w", "low_light", "alert", "label"]
if not SB_URL:
    db = sqlite3.connect("local.db", check_same_thread=False)
    db.execute("create table if not exists readings (id integer primary key autoincrement, created_at text, device_id text, voltage real, current real, irradiance real, temperature real, fault text, health text, confidence real, severity text, power_loss_pct real, power_w real, expected_power_w real, low_light int, alert int, label text)")

def sb_headers(extra=None):
    h = {"apikey": SB_KEY}
    if not SB_KEY.startswith("sb_"):          # legacy service_role JWT also goes in Authorization; new sb_secret_ keys do not
        h["Authorization"] = f"Bearer {SB_KEY}"
    return {**h, **(extra or {})}

def save(row):
    if SB_URL:
        r = httpx.post(f"{SB_URL}/rest/v1/readings", json=row, timeout=10,
                       headers=sb_headers({"Prefer": "return=minimal"}))
        if r.status_code >= 300:
            raise HTTPException(502, f"Supabase returned {r.status_code}: {r.text[:200]}")
    else:
        row = {**row, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        db.execute(f"insert into readings ({','.join(COLS)}) values ({','.join('?'*len(COLS))})", [row.get(c) for c in COLS])
        db.commit()

def fetch(limit):
    if SB_URL:
        r = httpx.get(f"{SB_URL}/rest/v1/readings", timeout=10, params={"order": "created_at.desc", "limit": limit},
                      headers=sb_headers())
        if r.status_code >= 300:
            raise HTTPException(502, f"Supabase returned {r.status_code}: {r.text[:200]}")
        try:
            return r.json()
        except ValueError:
            raise HTTPException(502, "Supabase did not return JSON. SUPABASE_URL must look like "
                                     f"https://<project-ref>.supabase.co (host now: {urlparse(SB_URL).netloc}). Got: {r.text[:100]!r}")
    cur = db.execute(f"select id,{','.join(COLS)} from readings order by id desc limit ?", (limit,))
    return [dict(zip(["id"] + COLS, x)) for x in cur.fetchall()]

# ---------- schema: accepts SI units or raw ESP32 units ----------
class Reading(BaseModel):
    device_id: str = "esp32-1"
    voltage: float                       # V
    current: float | None = None         # A
    current_ma: float | None = None      # mA (ESP32 INA219 output)
    irradiance: float | None = None      # W/m2
    light_lux: float | None = None       # lux (BH1750), converted to W/m2
    temperature: float                   # degC, sensor on the back of the module
    label: str | None = None             # optional ground truth when logging your own data

    @model_validator(mode="after")
    def need_units(self):
        if self.current is None and self.current_ma is None:
            raise ValueError("send current (A) or current_ma (mA)")
        if self.irradiance is None and self.light_lux is None:
            raise ValueError("send irradiance (W/m2) or light_lux")
        return self

    def si(self):
        i = self.current if self.current is not None else self.current_ma / 1000
        g = self.irradiance if self.irradiance is not None else self.light_lux / LUX_PER_WM2
        return max(self.voltage, 0.0), max(i, 0.0), max(g, 0.0), self.temperature

def check_key(key):
    if key != API_KEY:
        raise HTTPException(401, "bad or missing X-API-Key")

@app.post("/api/readings")
def ingest(r: Reading, x_api_key: str = Header(None)):
    """ESP32 calls this. Runs the model, stores reading + result, returns result."""
    check_key(x_api_key)
    V, I, G, T = r.si()
    res = predict(model, V, I, G, T, ALERT_MIN, sev_model)
    save({"device_id": r.device_id, "voltage": V, "current": I, "irradiance": G, "temperature": T,
          "fault": res["fault"], "health": res["health"], "confidence": res["confidence"],
          "severity": res["severity"], "power_loss_pct": res["power_loss_pct"], "power_w": res["power_w"],
          "expected_power_w": res["expected_power_w"], "low_light": res["low_light"], "alert": res["alert"],
          "label": r.label})
    return res

@app.post("/api/predict")
def predict_only(r: Reading):
    """Try the model without storing anything."""
    return predict(model, *r.si(), ALERT_MIN, sev_model)

@app.get("/api/readings")
def readings(limit: int = Query(100, le=1000)):
    return fetch(limit)

@app.get("/api/faults")
def faults():
    """Every fault class the loaded model knows, with its advice text. The dashboard reads this."""
    return {str(c): advice(str(c)) for c in model.classes_} | {"Insufficient light": "It is too dark to assess the panel."}

@app.get("/api/health")
def health():
    out = {"ok": True, "storage": "supabase" if SB_URL else "sqlite"}
    if SB_URL:
        out["supabase_host"] = urlparse(SB_URL).netloc      # host only, never the key
        try:
            fetch(1)
            out["db"] = "ok"
        except Exception as e:
            out["db"] = f"error: {getattr(e, 'detail', e)}"[:300]
    return out

app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
