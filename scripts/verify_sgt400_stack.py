import os, json, math, hashlib, time, pathlib, sys, requests
from datetime import datetime, timezone
from influxdb_client import InfluxDBClient
import pymysql
from kafka import KafkaConsumer, TopicPartition
R={}
def check(name, fn):
    try: R[name]=fn()
    except Exception as e: R[name]={"error":type(e).__name__}
def db():
    return pymysql.connect(host=os.environ["DB_HOST"],port=int(os.getenv("DB_PORT","3306")),user=os.environ["DB_USER"],password=os.environ["DB_PASSWORD"],database=os.environ["DB_DATABASE"],connect_timeout=8,read_timeout=12)
def mysql():
    with db() as c:
        with c.cursor() as cur:
            cur.execute("SHOW TABLES")
            out={}
            for (table,) in cur.fetchall():
                if table in {"users","user_sessions","password_reset_tokens"}: continue
                cur.execute("SELECT COUNT(*) FROM "+ "\x60"+table.replace("\x60","\x60\x60")+"\x60")
                out[table]=cur.fetchone()[0]
            return out
def influx():
    out={}
    with InfluxDBClient(url=os.environ["INFLUXDB_URL"],token=os.environ["INFLUXDB_TOKEN"],org=os.environ["INFLUXDB_ORG"],timeout=20000) as c:
        for b in dict.fromkeys([os.environ["INFLUXDB_BUCKET"],"compressor-data-validated"]):
            try:
                query=f'from(bucket: {json.dumps(b)}) |> range(start: -30m) |> group(columns: ["_measurement", "_field"]) |> count()'
                rows=c.query_api().query(query)
                out[b]={}
                for t in rows:
                    for rec in t.records:
                        m=rec.get_measurement()
                        out[b][m]=out[b].get(m,0)+int(rec.get_value())
            except Exception as e: out[b]={"error":type(e).__name__}
    return out
def kafka():
    c=KafkaConsumer(bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"],request_timeout_ms=12000,api_version_auto_timeout_ms=8000,enable_auto_commit=False)
    try:
        out={}
        for t in sorted(c.topics()):
            if t.startswith("__"): continue
            p=[TopicPartition(t,x) for x in c.partitions_for_topic(t) or []]
            if p:
                lo=c.beginning_offsets(p); hi=c.end_offsets(p)
                out[t]=sum(hi[x]-lo[x] for x in p)
        return out
    finally: c.close()
def prom():
    base="http://prometheus:9090"
    t=requests.get(base+"/api/v1/targets",timeout=10).json()["data"]["activeTargets"]
    out={"targets":[{"job":x["labels"].get("job"),"health":x["health"]} for x in t]}
    for q in ["up","sum(kafka_messages_produced_total)","sum(kafka_messages_consumed_total)","sum(dvr_validations_total)","sum(rtm_prediction_latency_seconds_count)","sum(rto_suggestions_generated_total)"]:
        z=requests.get(base+"/api/v1/query",params={"query":q},timeout=10).json()
        out[q]=[x["value"][1] for x in z["data"]["result"]]
    return out
def grafana():
    a=(os.getenv("GRAFANA_ADMIN_USER","admin"),os.getenv("GRAFANA_ADMIN_PASSWORD","admin"))
    g="http://grafana:3000"
    ds=requests.get(g+"/api/datasources",auth=a,timeout=10)
    ds.raise_for_status()
    out={"datasources":[]}
    for d in ds.json():
        h=requests.get(g+"/api/datasources/uid/"+d["uid"]+"/health",auth=a,timeout=15)
        out["datasources"].append({"name":d["name"],"http":h.status_code,"status":h.json().get("status") if h.headers.get("Content-Type","").startswith("application/json") else None})
        if d["type"]=="prometheus":
            p=requests.get(g+"/api/datasources/proxy/uid/"+d["uid"]+"/api/v1/query",params={"query":"up"},auth=a,timeout=15)
            out["prometheus_proxy_series"]=len(p.json().get("data",{}).get("result",[]))
        if d["type"]=="influxdb":
            bucket=json.dumps(os.environ["INFLUXDB_BUCKET"])
            flux=f'from(bucket: {bucket}) |> range(start: -5m) |> filter(fn: (r) => r._measurement == "compressor_metrics" and r._field == "Efficiency") |> last()'
            q=requests.post(g+"/api/ds/query",auth=a,json={"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"type":"influxdb","uid":d["uid"]},"query":flux,"intervalMs":1000,"maxDataPoints":20}]},timeout=20)
            results=q.json().get("results",{}).get("A",{})
            out["influx_query_http"]=q.status_code
            out["influx_query_frames"]=len(results.get("frames",[]))
    s=requests.get(g+"/api/search",auth=a,params={"type":"dash-db"},timeout=10)
    out["dashboards"]=[x.get("title") for x in s.json()] if s.ok else []
    return out
def api():
    h={} # Verify guest read-only mode, without generating or bypassing credentials
    out={}
    for path in ["/","/api/status/overview","/api/models/status","/api/data/real-time","/api/data/get_live_data","/api/data/dvr/latest?limit=3","/api/predict/rul","/api/rto/efficiency_history","/api/rto/suggestion","/api/predict/predict_vibration","/api/predict/predict_status","/api/predict/predict_dart","/api/control/status","/metrics"]:
        try:
            r=requests.get("http://localhost:5000"+path,headers=h,timeout=45)
            row={"http":r.status_code}
            if r.headers.get("content-type","").startswith("application/json"):
                j=r.json()
                row["records"]=len(j) if isinstance(j,list) else None
                if isinstance(j,dict):
                    row["keys"]=sorted(j)
                    if path=="/api/status/overview": row.update({k:j.get(k) for k in ("status","data_source","simulation")})
                    if path=="/api/data/real-time": row.update({"source":j.get("source"),"status":j.get("status"),"signal_count":len(j.get("signals",{}))})
                    if path=="/api/predict/rul": row["has_rul"]=isinstance(j.get("rul_value"),(int,float))
                    if path=="/api/predict/predict_dart": row.update({"code":j.get("code"),"prediction_count":len(j.get("Dart Predictions",[]))})
                    if path=="/api/models/status": row["loaded"]={k:v.get("model_loaded") for k,v in j.items() if isinstance(v,dict)}
            out[path]=row
        except Exception as e: out[path]={"error":type(e).__name__}
    return out
def mlflow():
    base="http://mlflow:5000/api/2.0/mlflow"
    def get(p,params):
        r=requests.get(base+p,params=params,timeout=20); r.raise_for_status(); return r.json()
    def post(p,j):
        r=requests.post(base+p,json=j,timeout=20); r.raise_for_status(); return r.json()
    name="SGT400 - imported validation evidence"
    r=requests.get(base+"/experiments/get-by-name",params={"experiment_name":name},timeout=15)
    if not r.ok and "--import-validation-evidence" not in sys.argv:
        return {"experiment":name,"runs":0,"evidence":"not imported"}
    eid=r.json()["experiment"]["experiment_id"] if r.ok else post("/experiments/create",{"name":name})["experiment_id"]
    imported=[]
    paths=[
      ("results/trl5/validation_results.json","UCI public recorded data; repository validation", "metrics"),
      ("results/model_optimization/training_summary.json","UCI public recorded data; repository validation", "holdout_metrics"),
      ("results/model_optimization/rtm_validation.json","Synthetic project dataset, not field telemetry","metrics"),
      ("results/model_optimization/rto_dynamics_validation.json","Synthetic project dataset, not field telemetry","dynamics_holdout_metrics"),
      ("results/model_optimization/vibration_transformer_validation.json","Synthetic project dataset, not field telemetry","holdout")]
    def flatten(x,prefix=""):
        out={}
        if isinstance(x,dict):
            for k,v in x.items(): out.update(flatten(v,(prefix+"."+str(k)).strip(".")))
        elif isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x): out[prefix]=float(x)
        return out
    for p,provenance,key in (paths if "--import-validation-evidence" in sys.argv else []):
        b=pathlib.Path(p).read_bytes(); sha=hashlib.sha256(b).hexdigest(); j=json.loads(b)
        q=post("/runs/search",{"experiment_ids":[eid],"filter":"tags.source_sha256 = '"+sha+"'","max_results":10})
        if q.get("runs"): imported.append({"file":p,"status":"existing"}); continue
        tm=int(time.time()*1000)
        run=post("/runs/create",{"experiment_id":eid,"start_time":tm,"tags":[{"key":"mlflow.runName","value":pathlib.Path(p).stem},{"key":"source_sha256","value":sha},{"key":"source_file","value":p},{"key":"source_commit","value":"3865030df2123a9ebe9f2221d846a04b4b31cfff"},{"key":"provenance","value":provenance},{"key":"run_kind","value":"historical-validation-import-not-new-training"}]})
        rid=run["run"]["info"]["run_id"]
        metrics=[{"key":k,"value":v,"timestamp":tm,"step":0} for k,v in flatten(j.get(key,{})).items()]
        for i in range(0,len(metrics),100): post("/runs/log-batch",{"run_id":rid,"metrics":metrics[i:i+100]})
        post("/runs/update",{"run_id":rid,"status":"FINISHED","end_time":int(time.time()*1000)})
        imported.append({"file":p,"metric_count":len(metrics),"status":"imported"})
    runs=post("/runs/search",{"experiment_ids":[eid],"max_results":100}).get("runs",[])
    return {"experiment":name,"runs":len(runs),"evidence":imported}
for n,f in [("mysql",mysql),("influx",influx),("kafka",kafka),("prometheus",prom),("grafana",grafana),("api",api),("mlflow",mlflow)]: check(n,f)
print("SGT400_EVIDENCE="+json.dumps(R,default=str,ensure_ascii=True))
