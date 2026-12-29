"""Local Prometheus exporter and Grafana provisioning for the read-only offline replay."""
import argparse
import json
import math
import re
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

API = "http://127.0.0.1:15003/api"
UID = "sgt400-offline-prom"
DATA_SOURCE = {"type": "prometheus", "uid": UID}
OPENER = build_opener(ProxyHandler({}))


class Metrics:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = Counter()
        self.rows_observed = 0
        self.last_row = None

    def scrape(self):
        results = {}
        latency = {}
        with self.lock:
            for name, path in (("snapshot", "/data/real-time"), ("dvr_rules", "/data/dvr/latest")):
                started = time.monotonic()
                try:
                    with OPENER.open(API + path, timeout=3) as reply:
                        results[name] = json.load(reply)
                    self.requests[name, "success"] += 1
                except (OSError, ValueError):
                    self.requests[name, "error"] += 1
                latency[name] = time.monotonic() - started
            lines = [
                "# HELP sgt400_offline_api_requests_total Requests actually made by the offline exporter.",
                "# TYPE sgt400_offline_api_requests_total counter",
            ]
            for (name, status), count in sorted(self.requests.items()):
                lines.append(f'sgt400_offline_api_requests_total{{endpoint="{name}",result="{status}"}} {count}')
            lines.extend(["# TYPE sgt400_offline_api_latency_seconds gauge"])
            for name, seconds in latency.items():
                lines.append(f'sgt400_offline_api_latency_seconds{{endpoint="{name}"}} {seconds}')
            snap = results.get("snapshot")
            if isinstance(snap, dict) and snap.get("status") == "available":
                signals = {k:v for k,v in snap.get("signals",{}).items()
                           if re.fullmatch(r"[A-Za-z0-9_]+",k) and isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)}
                row = snap.get("row_index")
                if row != self.last_row:
                    self.rows_observed += 1
                    self.last_row = row
                lines += ["# TYPE sgt400_offline_rows_observed_total counter",
                          f"sgt400_offline_rows_observed_total {self.rows_observed}",
                          "# TYPE sgt400_offline_numeric_channels gauge",
                          f"sgt400_offline_numeric_channels {len(signals)}",
                          "# TYPE sgt400_offline_signal gauge"]
                for key, value in signals.items():
                    lines.append(f'sgt400_offline_signal{{channel="{key}"}} {value}')
            dvr = results.get("dvr_rules")
            if isinstance(dvr,list) and dvr and isinstance(dvr[0],dict):
                rules = [v for k,v in dvr[0].items() if k.startswith("rule_") and k != "rule_violation_flag" and isinstance(v,bool)]
                if rules:
                    passed = sum(rules)
                    lines += ["# TYPE sgt400_offline_dvr_rule_count gauge",
                              f'sgt400_offline_dvr_rule_count{{result="passed"}} {passed}',
                              f'sgt400_offline_dvr_rule_count{{result="failed"}} {len(rules)-passed}',
                              "# TYPE sgt400_offline_dvr_rule_pass_ratio gauge",
                              f"sgt400_offline_dvr_rule_pass_ratio {passed/len(rules)}"]
            lines += ["# TYPE sgt400_offline_source_up gauge",
                      f"sgt400_offline_source_up {int(isinstance(snap,dict) and snap.get('status') == 'available')}"]
            return "\n".join(lines) + "\n"


def serve(port=15004):
    metrics = Metrics()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            data = metrics.scrape().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def log_message(self, *_): pass
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as http:
        print(f"Offline replay metrics http://127.0.0.1:{port}/metrics", flush=True)
        http.serve_forever()


def panel(i, title, expr, legend, unit="short"):
    return {"id":i, "title":title, "type":"timeseries", "datasource":DATA_SOURCE,
            "gridPos":{"h":8,"w":12,"x":12*((i-1)%2),"y":8*((i-1)//2)},
            "targets":[{"refId":"A","expr":expr,"legendFormat":legend,"datasource":DATA_SOURCE}],
            "fieldConfig":{"defaults":{"unit":unit},"overrides":[]},
            "options":{"legend":{"displayMode":"list","placement":"bottom","showLegend":True}}}


def dashboards():
    groups = [
        ("sgt400-offline-system", "SGT400 Offline | System Overview", [
            ("Local API request rate", 'sum by(endpoint) (rate(sgt400_offline_api_requests_total{result="success"}[1m]))', "{{endpoint}}", "reqps"),
            ("Measured local API response latency", "1000 * sgt400_offline_api_latency_seconds", "{{endpoint}}", "ms"),
            ("Replay samples observed by exporter", "sgt400_offline_rows_observed_total", "Observed samples", "short"),
            ("Available numeric telemetry channels", "sgt400_offline_numeric_channels", "Channels", "short"),
            ("Replay inlet and outlet pressure", 'sgt400_offline_signal{channel=~"Pressure_In|Pressure_Out"}', "{{channel}}", "pressurebar"),
        ]),
        ("sgt400-offline-quality", "SGT400 Offline | Data Quality and Telemetry", [
            ("DVR rule pass ratio (pointwise + rate checks only)", "100 * sgt400_offline_dvr_rule_pass_ratio", "Rule pass ratio", "percent"),
            ("DVR passed and failed rule counts", "sgt400_offline_dvr_rule_count", "{{result}}", "short"),
            ("Recorded RTM anomaly score and flag (dataset)", 'sgt400_offline_signal{channel=~"Anomaly_Score|Final_Anomaly"}', "{{channel}}", "short"),
            ("Replay efficiency and load factor", '100 * sgt400_offline_signal{channel=~"Efficiency|Load_Factor"}', "{{channel}}", "percent"),
        ]),
    ]
    for uid,title,items in groups:
        yield {"uid":uid,"title":title,"schemaVersion":39,"version":1,
               "tags":["SGT400","offline-replay","synthetic-dataset"],"timezone":"browser",
               "description":"Local read-only synthetic project dataset replay. No live plant measurements, Kafka metrics, or invented corrections.",
               "refresh":"5s","time":{"from":"now-15m","to":"now"},
               "panels":[panel(i,*item) for i,item in enumerate(items,1)]}


def prepare(root):
    root = root.resolve()
    for p in ("provisioning/datasources","provisioning/dashboards","provisioning/plugins","provisioning/alerting","dashboards","grafana-data","prometheus-data"):
        (root/p).mkdir(parents=True, exist_ok=True)
    (root/"prometheus.yml").write_text("""global:
  scrape_interval: 5s
  evaluation_interval: 5s
scrape_configs:
  - job_name: sgt400_offline_replay
    static_configs:
      - targets: ['127.0.0.1:15004']
""",encoding="utf-8")
    (root/"provisioning/datasources/offline.yml").write_text(f"""apiVersion: 1
datasources:
  - name: SGT400 Offline Prometheus
    type: prometheus
    uid: {UID}
    access: proxy
    url: http://127.0.0.1:19090
    isDefault: true
    editable: false
""",encoding="utf-8")
    path = (root/"dashboards").as_posix()
    (root/"provisioning/dashboards/offline.yml").write_text(f"""apiVersion: 1
providers:
  - name: Offline replay
    orgId: 1
    folder: SGT400 Offline
    type: file
    disableDeletion: true
    editable: false
    options:
      path: '{path}'
""",encoding="utf-8")
    for dash in dashboards():
        (root/"dashboards"/(dash["uid"]+".json")).write_text(json.dumps(dash,indent=2),encoding="utf-8")
    print(f"Provisioned two offline dashboards in {root}",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare",type=Path)
    parser.add_argument("--port",type=int,default=15004)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare)
    else:
        serve(args.port)
