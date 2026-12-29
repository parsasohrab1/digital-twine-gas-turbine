import argparse
import ast
import csv
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import islice
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from urllib.request import urlopen
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "datasets" / "MASTER_DATASET.csv"
CACHE = ROOT / ".offline-replay-evidence.json"
EVIDENCE_PATHS = {
    "/data/dvr/latest": "/data/dvr/latest?limit=3",
    "/predict/rul": "/predict/rul",
    "/rto/suggestion": "/rto/suggestion",
    "/predict/predict_vibration": "/predict/predict_vibration",
    "/data/operations": "/data/operations",
}
SOURCE = "offline_master_dataset_replay"

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def load_rows(path=DATA, limit=7200):
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        for raw in islice(csv.DictReader(file), limit):
            values = {}
            for key, value in raw.items():
                if key in ("Timestamp", "Status") or value is None:
                    continue
                try:
                    n = float(value)
                    if math.isfinite(n):
                        values[key] = n
                except (ValueError, TypeError):
                    pass
            rows.append((raw["Timestamp"], values))
    if not rows:
        raise ValueError("No dataset rows")
    return rows

def capture():
    existing = {}
    if CACHE.exists():
        try:
            existing = json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    def one(item):
        key, path = item
        try:
            with urlopen("http://127.0.0.1:15000/api" + path, timeout=5) as response:
                data = json.load(response)
            if data and not (isinstance(data, dict) and ("error" in data or data.get("status") == "unavailable")):
                return key, {"captured_at": utc_now(), "data": data}
        except (OSError, ValueError, URLError):
            pass
        return key, None
    with ThreadPoolExecutor(max_workers=5) as pool:
        for key, result in pool.map(one, EVIDENCE_PATHS.items()):
            if result:
                existing[key] = result
    CACHE.write_text(json.dumps(existing, allow_nan=False), encoding="utf-8")
    print("Captured endpoints:", ", ".join(existing), flush=True)
    return existing

def project_rules():
    tree = ast.parse((ROOT / "backend/ml/dvr_processor.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "RULE_THRESHOLDS":
            return ast.literal_eval(node.value)
    raise ValueError("DVR thresholds not found")

def rule_evidence(values, previous, thresholds):
    t = thresholds
    checks = {}
    for name, field, prefix in (
        ("pressure_in","Pressure_In","PRESSURE_IN"), ("temperature_in","Temperature_In","TEMPERATURE_IN"),
        ("flow_rate","Flow_Rate","FLOW_RATE"), ("efficiency","Efficiency","EFFICIENCY"),
        ("vibration","Vibration","VIBRATION"), ("ambient_temp","Ambient_Temperature","AMBIENT_TEMP"),
        ("power","Power_Consumption","POWER"),
    ):
        if field in values:
            checks["rule_"+name] = t[prefix+"_MIN"] <= values[field] <= t[prefix+"_MAX"]
    if "Pressure_Out" in values and "Pressure_In" in values:
        checks["rule_pressure_diff"] = t["PRESSURE_DIFF_MIN"] <= values["Pressure_Out"]-values["Pressure_In"] <= t["PRESSURE_DIFF_MAX"]
    for name, field, limit in (("temp_roc","Temperature_In","TEMP_ROC_LIMIT"),("vib_roc","Vibration","VIB_ROC_LIMIT"),("pressure_roc","Pressure_In","PRESSURE_ROC_LIMIT")):
        if field in values and field in previous:
            checks["rule_"+name] = abs(values[field]-previous[field]) < t[limit]
    return {**checks, "all_rules_pass":all(checks.values()), "rule_violation_flag":not all(checks.values())}

def load_benchmarks():
    root = ROOT / "results/model_optimization"
    def read_csv(name):
        with (root / name).open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))
    return (read_csv("rul_cmapss/FD001_test_predictions.csv"),
            read_csv("vibration_transformer_holdout_predictions.csv"),
            json.loads((root / "rto_dynamics_validation.json").read_text(encoding="utf-8")))

class Replay:
    def __init__(self, rows, evidence=None, seconds=2):
        self.rows, self.evidence, self.seconds = rows, evidence or {}, seconds
        self.started = time.monotonic()
        self.thresholds = project_rules()
        self.rul_bench, self.vibration_bench, self.rto_bench = load_benchmarks()
        self.requests = 0
    def index(self):
        return int((time.monotonic() - self.started) / self.seconds) % len(self.rows)
    def response(self, path, query):
        self.requests += 1
        i = self.index()
        original, signals = self.rows[i]
        if path == "/data/real-time":
            return 200, {"status":"available", "simulation":True, "source":SOURCE,
                         "timestamp":utc_now(), "recorded_timestamp":original, "row_index":i,
                         "signals":signals}
        if path in ("/data/series", "/rto/efficiency_history"):
            field = query.get("field", ["Pressure_In"])[0] if path == "/data/series" else "Efficiency"
            records = [{"time":stamp.replace(" ", "T")+"Z", "value":v[field]}
                       for stamp, v in self.rows[max(0,i-119):i+1] if field in v]
            if path == "/rto/efficiency_history":
                return 200, [{"time":r["time"], "efficiency":r["value"]*100} for r in records]
            return 200, {"field":field, "source":SOURCE, "simulation":True,
                         "status":"available" if records else "unavailable", "records":records}
        if path == "/health":
            return 200, {"status":"ok", "source":SOURCE, "rows":len(self.rows), "recorded_endpoints":list(self.evidence)}
        if path == "/data/dvr/latest":
            checks = rule_evidence(signals, self.rows[max(0,i-1)][1], self.thresholds)
            return 200, [{**signals, **checks, "_time":utc_now(), "recorded_timestamp":original,
                          "evidence_source":"offline pointwise and rate-of-change DVR rules only"}]
        if path == "/data/operations" and path not in self.evidence:
            return 200, {"source":SOURCE,"timestamp":utc_now(),
                         "services":{"Offline replay API":"up","Docker services":"not queried in offline mode"},
                         "offline_stats":{"dataset_rows":len(self.rows),"replay_row":i,
                                          "numeric_channels":len(signals),"local_api_requests":self.requests},
                         "counts":{},"kafka_offsets":{},"metrics":{}}
        if path == "/predict/rul" and path not in self.evidence:
            row = self.rul_bench[i % len(self.rul_bench)]
            return 200, {"source":"NASA C-MAPSS FD001 holdout benchmark",
                         "benchmark_predicted_rul":float(row["predicted_rul"]),
                         "benchmark_actual_rul":float(row["actual_rul_capped"]),
                         "benchmark_unit":int(row["unit"])}
        if path == "/predict/predict_vibration" and path not in self.evidence:
            row = self.vibration_bench[i % len(self.vibration_bench)]
            return 200, [{"source":"Synthetic project held-out benchmark; not current replay row",
                          "recorded_timestamp":row["Timestamp"], "actual_vibration":float(row["actual_vibration"]),
                          "predicted_vibration":float(row["predicted_vibration"]),
                          "absolute_error":float(row["absolute_error"])}]
        if path == "/rto/suggestion" and path not in self.evidence:
            metric = self.rto_bench["model_based_grid_optimizer"]
            return 200, {"source":"Offline holdout validation (not a current advisory)",
                         "suggestion_text":f"Offline grid optimizer validation: mean reward {metric['mean_reward_per_step']:.3f}; tested load factor range {metric['load_factor_min']:.3f} - {metric['load_factor_max']:.3f}. No current advisory or command."}
        if path in EVIDENCE_PATHS:
            saved = self.evidence.get(path)
            if not saved:
                return 503, {"status":"unavailable", "source":SOURCE, "error":"No recorded evidence for this endpoint"}
            # Keep original persisted values and timestamps. Never mark them as current service probes.
            return 200, saved["data"]
        return 404, {"error":"Endpoint not included in read-only offline replay"}

def serve(replay, port):
    class Handler(BaseHTTPRequestHandler):
        def cors(self):
            origin = self.headers.get("Origin")
            if origin in ("http://localhost:5192", "http://127.0.0.1:5192"):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        def reply(self, code, body):
            encoded = json.dumps(body, allow_nan=False).encode()
            self.send_response(code)
            self.cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        def do_OPTIONS(self):
            self.send_response(204)
            self.cors()
            self.end_headers()
        def do_GET(self):
            url = urlsplit(self.path)
            if not url.path.startswith("/api/"):
                return self.reply(404, {"error":"Not found"})
            self.reply(*replay.response(url.path[4:], parse_qs(url.query)))
        def do_POST(self): self.reply(405, {"error":"Offline replay is read-only"})
        do_PUT = do_PATCH = do_DELETE = do_POST
        def log_message(self, *_): pass
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as http:
        print(f"Read-only offline replay: http://127.0.0.1:{port}/api/health", flush=True)
        http.serve_forever()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=15003)
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    evidence = capture() if args.capture else json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    serve(Replay(load_rows(), evidence), args.port)

if __name__ == "__main__":
    main()
