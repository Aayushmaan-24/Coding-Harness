import json
import time
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "http://127.0.0.1:8000"
TASK = "Create hello.py that prints hi, and run it."

def call(path, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(API + path, data=data, headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read().decode()

def one(_):
    t0 = time.time()
    rid = json.loads(call("/runs", {"task": TASK, "mode": "single"}))["run_id"]
    while json.loads(call(f"/runs/{rid}"))["status"] == "running":
        time.sleep(1)
    events = call(f"/runs/{rid}/events")
    ok = '"type": "done"' in events and '"type": "error"' not in events
    return ok, time.time() - t0

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=n) as pool:
        results = list(pool.map(one, range(n)))
    times = sorted(t for _, t in results)
    ok = sum(1 for o, _ in results if o)
    print(f"{ok}/{n} succeeded in {time.time() - t0:.0f}s total")
    print(f"latency p50={times[len(times) // 2]:.1f}s  max={times[-1]:.1f}s")
