"""Sends 10 fake readings to your running server.  Usage:  python send_test_readings.py [API_KEY]"""
import json, sys, time, urllib.request
KEY = sys.argv[1] if len(sys.argv) > 1 else "mykey123"
URL = "http://localhost:8000/api/readings"
TESTS = [
 ("Healthy, bright sun", {"voltage": 19.0, "current": 0.50, "irradiance": 950, "temperature": 38}),
 ("Healthy, mid sun",    {"voltage": 19.5, "current": 0.30, "irradiance": 600, "temperature": 33}),
 ("Light dust",          {"voltage": 19.2, "current": 0.40, "irradiance": 900, "temperature": 36}),
 ("Degradation",         {"voltage": 18.0, "current": 0.33, "irradiance": 850, "temperature": 40}),
 ("Hotspot",             {"voltage": 15.0, "current": 0.28, "irradiance": 800, "temperature": 45}),
 ("PID",                 {"voltage": 11.5, "current": 0.30, "irradiance": 800, "temperature": 38}),
 ("Partial shading",     {"voltage": 16.0, "current": 0.20, "irradiance": 800, "temperature": 35}),
 ("Open circuit",        {"voltage": 19.5, "current": 0.01, "irradiance": 800, "temperature": 35}),
 ("Short circuit",       {"voltage": 0.4,  "current": 0.45, "irradiance": 800, "temperature": 35}),
 ("Night",               {"voltage": 2.0,  "current": 0.0,  "irradiance": 5,   "temperature": 22}),
]
for name, body in TESTS:
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "X-API-Key": KEY})
    r = json.load(urllib.request.urlopen(req))
    print(f"{name:20s} -> {r['fault']:18s} {r['severity']:9s} loss {r['power_loss_pct']:5.1f}%  alert={r['alert']}")
    time.sleep(1)
