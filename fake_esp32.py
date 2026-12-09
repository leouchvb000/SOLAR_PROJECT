"""Fake ESP32: sends a live stream of readings to your server, in the same format as the real firmware.
Usage:
  python fake_esp32.py YOUR_API_KEY                     # auto: healthy, then different faults in turn
  python fake_esp32.py YOUR_API_KEY --mode shading      # hold one condition
  python fake_esp32.py YOUR_API_KEY --url http://localhost:8000/api/readings
Modes: auto, healthy, shading, dust, hotspot, pid, open, short
Stop with Ctrl+C."""
import argparse, json, math, random, time, urllib.request, urllib.error

ap = argparse.ArgumentParser()
ap.add_argument("key")
ap.add_argument("--url", default="https://solar-project-qk38.onrender.com/api/readings")
ap.add_argument("--mode", default="auto")
ap.add_argument("--interval", type=float, default=5.0, help="seconds between readings")
ap.add_argument("--count", type=int, default=0, help="stop after N readings (0 = forever)")
a = ap.parse_args()

# (mode, how many readings) used by auto mode
SCRIPT = [("healthy", 8), ("shading", 5), ("healthy", 4), ("dust", 4), ("healthy", 4),
          ("open", 3), ("healthy", 3), ("hotspot", 4), ("healthy", 3), ("pid", 4), ("healthy", 4), ("short", 2)]

def reading(mode, t):
    G = 650 + 300 * math.sin(t / 25) + random.uniform(-25, 25)          # sunlight drifts like passing clouds
    T = 25 + 0.014 * G + random.uniform(-0.4, 0.4)
    V = 19.2 + random.uniform(-0.3, 0.3)
    I = 0.52 * G / 1000 * random.uniform(0.98, 1.02)
    if mode == "shading":  V *= 0.83; I *= 0.48
    elif mode == "dust":   I *= 0.85
    elif mode == "hotspot": V *= 0.78; I *= 0.67; T += 10
    elif mode == "pid":    V *= 0.60; I *= 0.72
    elif mode == "open":   V = 20.3 + random.uniform(-.1, .1); I = 0.004
    elif mode == "short":  V = 0.4; I = 0.55 * G / 1000
    # same fields and units the real ESP32 sends: mV-free volts, mA, lux
    return {"device_id": "fake-esp32", "voltage": round(V, 2), "current_ma": round(I * 1000, 1),
            "light_lux": round(G * 120), "temperature": round(T, 1)}

def plan():
    if a.mode != "auto":
        while True: yield a.mode
    while True:
        for m, n in SCRIPT:
            for _ in range(n): yield m

n = 0
for mode in plan():
    body = reading(mode, n)
    req = urllib.request.Request(a.url, json.dumps(body).encode(), {"Content-Type": "application/json", "X-API-Key": a.key})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=90))
        print(f"#{n+1:03d} sending '{mode:8s}' V={body['voltage']:5.2f} I={body['current_ma']:6.1f}mA "
              f"-> {r['fault']:16s} {r['severity']:9s} loss {r['power_loss_pct']:5.1f}% alert={r['alert']}")
    except urllib.error.HTTPError as e:
        print(f"#{n+1:03d} server said {e.code}: {e.read().decode()[:120]}")
        if e.code == 401: print("Wrong API key. Stopping."); break
    except Exception as e:
        print(f"#{n+1:03d} could not reach the server ({e}). It may be waking up; retrying.")
    n += 1
    if a.count and n >= a.count: break
    time.sleep(a.interval)
