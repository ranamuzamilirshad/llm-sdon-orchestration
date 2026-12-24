"""Small helpers shared by the experiment scripts (standard library only)."""
import json
import statistics
import time
import urllib.error
import urllib.request

SERVER = "http://127.0.0.1:5000"


def call(method, path, body=None, timeout=4000):
    """Calls the SDON server. Returns (status_code, json_body, elapsed_ms)."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        SERVER + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read()
            code = resp.status
    except urllib.error.HTTPError as err:
        payload = err.read()
        code = err.code
    elapsed = (time.perf_counter() - started) * 1000
    try:
        parsed = json.loads(payload or b"{}")
    except ValueError:
        parsed = {"raw": payload.decode(errors="replace")}
    return code, parsed, elapsed


def pct(values, q):
    """Percentile with linear interpolation (q in 0..100)."""
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    k = (len(values) - 1) * q / 100
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def summary_stats(values):
    values = [v for v in values if v is not None]
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "mean": round(statistics.mean(values), 2),
        "median": round(pct(values, 50), 2),
        "p95": round(pct(values, 95), 2),
        "max": round(max(values), 2),
    }


def server_ok():
    try:
        code, body, _ = call("GET", "/api/system/status", timeout=10)
        return code == 200, body
    except Exception as error:  # noqa: BLE001
        return False, {"error": str(error)}
