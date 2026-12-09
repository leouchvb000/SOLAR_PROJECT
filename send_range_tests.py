"""Sends 10 test readings across different irradiance ranges.
Usage:  python send_range_tests.py YOUR_API_KEY [URL]
Default URL is your Render app."""
import json, sys, time, urllib.request
KEY = sys.argv[1] if len(sys.argv) > 1 else "change-me"
URL = sys.argv[2] if len(sys.argv) > 2 else "https://solar-project-qk38.onrender.com/api/readings"
TESTS = [
 ("60-150   healthy",         {"voltage": 16.10, "current": 0.049, "irradiance": 92,  "temperature": 51.1}),
 ("150-250  dust",            {"voltage": 17.50, "current": 0.057, "irradiance": 156, "temperature": 45.7}),
 ("250-350  partial shading", {"voltage": 14.48, "current": 0.064, "irradiance": 323, "temperature": 45.2}),
 ("350-450  degradation",     {"voltage": 17.82, "current": 0.150, "irradiance": 377, "temperature": 32.1}),
 ("450-550  hotspot",         {"voltage": 15.42, "current": 0.149, "irradiance": 512, "temperature": 25.7}),
 ("550-650  PID",             {"voltage": 9.31,  "current": 0.230, "irradiance": 578, "temperature": 19.7}),
 ("650-750  open circuit",    {"voltage": 20.27, "current": 0.001, "irradiance": 693, "temperature": 35.4}),
 ("750-850  short circuit",   {"voltage": 0.32,  "current": 0.386, "irradiance": 844, "temperature": 32.1}),
 ("850-950  healthy",         {"voltage": 20.93, "current": 0.438, "irradiance": 882, "temperature": 35.9}),
 ("950+     partial shading", {"voltage": 17.52, "current": 0.229, "irradiance": 970, "temperature": 38.3}),
]
for name, body in TESTS:
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "X-API-Key": KEY})
    r = json.load(urllib.request.urlopen(req, timeout=90))
    print(f"{name:25s} -> {r['fault']:16s} {r['severity']:9s} loss {r['power_loss_pct']:5.1f}%  alert={r['alert']}")
    time.sleep(1)
