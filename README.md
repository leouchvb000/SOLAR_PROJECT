# PV Fault Detection: ESP32 + API + dashboard

ESP32 (INA219 V/I, BH1750 light, panel-back temperature) -> POST /api/readings -> model gives fault, health,
severity (power shortfall vs expected) and alert -> stored (Supabase, or local SQLite for testing) -> dashboard at `/`.

## 1. Run it on your laptop first (10 minutes)
```
python -m venv venv && venv\Scripts\activate      # Windows
pip install -r requirements.txt
python train_model.py                             # makes model.joblib + severity_model.joblib (ready ones are included)
set API_KEY=mykey123                              # PowerShell: $env:API_KEY="mykey123"
uvicorn main:app --host 0.0.0.0 --port 8000
```
Open http://localhost:8000 . Allow Python through Windows Firewall (private network) or the ESP32 cannot reach you.
In the .ino set `WIFI_SSID/WIFI_PASS`, `API_KEY = "mykey123"` and `API_URL = "http://<laptop-IP>:8000/api/readings"`.
Laptop and ESP32 must be on the same Wi-Fi (with a Windows hotspot the laptop is usually 192.168.137.1; confirm with `ipconfig`).

## 2. Put it in the cloud
1. Supabase: new project -> SQL Editor -> run `schema.sql`. Copy Project URL and the `service_role` key (Settings -> API). Keep that key secret and only on the server.
2. Push this folder to GitHub, create a Render (or Railway/Fly.io) Web Service from the Dockerfile.
3. Environment variables: `API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, optional `ALERT_MIN_SEVERITY` (Low/Moderate/Critical).
4. Change `API_URL` in the .ino to `https://<your-app>.onrender.com/api/readings`. Free tiers sleep when idle; first request can take ~30 s.

## 3. Make it work on YOUR panel (important)
The shipped model learned from the public/synthetic CSV. Real sensors and your 10 W panel will differ, so log your own labelled data (synopsis objective 4):
1. Set `LABEL = "No Fault"` in the .ino, upload, run in sun for a while. Then repeat with a safe real fault each time, changing `LABEL`:
   `Partial Shading` (cover part of the panel with cardboard), `Dust` (light layer of fine powder), `Open Circuit` (disconnect the load),
   `Hotspot`/`PID`/`Degradation` only if you can emulate them safely, otherwise skip those classes.
2. Export the `readings` table as CSV (Supabase -> Table editor -> Export), then `python train_model.py --own readings.csv` and redeploy `model.joblib`.
3. Set `LABEL = ""` again for normal monitoring.

## Behaviour notes
- Below 50 W/m2 (night or heavy cloud) it reports "Insufficient light" and raises no alert.
- Severity is now predicted by a second ML model (`severity_model.joblib`). It has no real severity labels yet, so it learned the power-shortfall rule (<15% Normal, 15-35% Low, 35-70% Moderate, >70% Critical) from raw V, I, irradiance, temperature. The API also returns `severity_rule` (formula) for comparison. To teach it real judgements, add a `severity` column (Normal/Low/Moderate/Critical) to your own CSV and run `python train_model.py --own readings.csv`.
- BH1750 reads lux, converted to W/m2 by lux/120 (sunlight approximation). Calibrate against a reference (`LUX_SCALE`, `LUX_PER_WM2`). The INA219 shunt is fine for your 0.58 A panel.
- API: `POST /api/readings` (header X-API-Key), `POST /api/predict` (no storage), `GET /api/readings?limit=`, `GET /api/health`, interactive docs at `/docs`.
