"""Regenerate the dashboard's offline evaluation evidence from checked-in reports.
No invented metrics, no online/model deployment claim. Run from any directory.
"""
import json
import math
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "results/model_optimization"
OUTPUT = ROOT / "frontend/src/features/telemetry/modelPerformance.json"

def report(filename):
    return json.loads((REPORTS / filename).read_text(encoding="utf-8"))

def finite(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None

def improvement(current, baseline):
    return 100 * (baseline-current)/baseline if finite(current) is not None and finite(baseline) is not None and baseline > 0 else None

def build():
    rows, candidates = [], []
    synth = "Generated project dataset; not field telemetry"
    uci = "UCI Gas Turbine CO and NOx; previously inspected temporal holdout, independent confirmation required"
    nasa = "NASA C-MAPSS simulated run-to-failure; not SGT400 field data"
    def add(group, target, model, source, dataset, split, metrics, accuracy=None, optimization=None, status="Offline benchmark; deployment not certified"):
        rows.append(dict(group=group,target=target,model=model,source="results/model_optimization/"+source,dataset=dataset,split=split,accuracy=accuracy,optimization=optimization,status=status,metrics={k:finite(v) for k,v in metrics.items()}))
    def score(label,value):
        return dict(label=label,value=finite(value))
    def candidate(group,target,name,chosen,metrics,source):
        candidates.append(dict(group=group,target=target,model=name,selected=name==chosen,source="results/model_optimization/"+source,metrics={k:finite(v) for k,v in metrics.items()}))
    kpi=report("kpi_benchmark.json")
    for target,v in kpi["targets"].items():
        m=v["holdout_test"]
        add("KPI",target,v["selected_model"],"kpi_benchmark.json",uci,"14,691 previously inspected holdout rows; 3-fold walk-forward selection", {k:m[k] for k in ("r2","mae","rmse","wape_pct","accuracy_within_10pct","accuracy_within_20pct")},score("Within 5% relative error",m["accuracy_within_5pct"]),score("RMSE reduction vs median baseline",v["improvement_vs_median_baseline_pct"]["rmse"]))
        for name,a in v["validation_candidates"].items():
            candidate("KPI",target,name,v["selected_model"],{"rmse":a["mean_rmse"],"mae":a["mean_mae"],"r2":a["mean_r2"]},"kpi_benchmark.json")
    rtm=report("rtm_validation.json"); m=rtm["metrics"]
    add("RTM","Anomaly detection","RandomForestClassifier","rtm_validation.json",synth,"Chronological 80/20; 20,000 test rows",{k:m[k] for k in ("balanced_accuracy","anomaly_precision","anomaly_recall","anomaly_f1","roc_auc_anomaly","pr_auc_anomaly","tn","fp","fn","tp")},score("Classification accuracy",100*m["accuracy"]))
    rul=report("rul_cmapss/benchmark.json")
    for target,v in rul["sets"].items():
        m=v["official_test"]
        add("RUL",target,v["selected_model"],"rul_cmapss/benchmark.json",nasa,f"Official test: {v['test_engines']} engines; errors in cycles",{k:m[k] for k in ("r2","mae","rmse","phm_asymmetric_score")},score("Within +/- 20 cycles",m["within_20_cycles_pct"]))
        for name,a in v["validation_candidates"].items():
            candidate("RUL",target,name,v["selected_model"],{"rmse":a["rmse"],"mae":a["mae"],"r2":a["r2"]},"rul_cmapss/benchmark.json")
    vib=report("vibration_transformer_benchmark.json"); m=vib["holdout"]
    add("PdM","Vibration forecast (hybrid)",vib["selected_model"],"vibration_transformer_benchmark.json",synth,f"Chronological holdout: {m['samples']} samples",{k:m[k] for k in ("r2","mae","rmse","wape_pct","mase","rmsse")},optimization=score("RMSE reduction vs persistence",improvement(m["rmse"],vib["persistence_baseline"]["rmse"])))
    for name,a in vib["cv"].items():
        candidate("PdM","Vibration forecast",name,vib["selected_model"],{"rmse":a["mean_rmse"],"mae":a["mean_mae"],"r2":mean(f["r2"] for f in a["folds"])},"vibration_transformer_benchmark.json")
    dyn=report("rto_dynamics_benchmark.json")
    for target,v in dyn["targets"].items():
        add("RTO",target,v["selected_model"],"rto_dynamics_benchmark.json",synth,f"Temporal holdout: {dyn['holdout_rows']} rows",v["holdout"])
        for name,a in v["candidate_results"].items():
            candidate("RTO",target,name,v["selected_model"],{"rmse":a["mean_rmse"],"r2":a["mean_r2"]},"rto_dynamics_benchmark.json")
    rto=report("rto_dynamics_validation.json")
    grid=rto["model_based_grid_optimizer"]; ppo=rto["shipped_ppo_artifact"]
    for name,v in [("Grid optimizer",grid),("Shipped PPO",ppo)]:
        add("RTO","Policy simulation",name,"rto_dynamics_validation.json",synth,"Offline comparison; no industrial command or field gain",{ "mean_reward_per_step":v["mean_reward_per_step"],"predicted_violations":sum(v["mean_predicted_constraint_violations"].values()),"e_stops":v["e_stops"]},optimization=score("Mean reward uplift vs PPO",100*(grid["mean_reward_per_step"]-ppo["mean_reward_per_step"])/ppo["mean_reward_per_step"]) if name=="Grid optimizer" else None,status="Offline model-based evaluation; not proof of plant optimization")
    adoption=report("acceptance_report.json")["subsystems"]["RTO_PPO_REPLACEMENT"]
    add("RTO","PPO replacement","Candidate PPO","acceptance_report.json",synth,"Acceptance criteria C1-C5",{},status=adoption["status"]+": "+adoption["reason"])
    add("DVR","Rule-based / PCA / WLS / Grubbs","Validation pipeline","acceptance_report.json", "No labelled evaluation located in these reports","No verified labelled accuracy or baseline comparison",{},status="Accuracy and optimization rate unavailable")
    add("PdM","DART ONNX","DART","acceptance_report.json","No matching evaluated model contract located","No verified evaluation",{},status="Accuracy and optimization rate unavailable")
    return rows,candidates

def main():
    rows,candidates=build()
    # One record per physical source line, so users can locate each evidence record.
    def block(items): return ",\n".join("    "+json.dumps(row,ensure_ascii=True,allow_nan=False) for row in items)
    OUTPUT.write_text('{\n  "models": [\n'+block(rows)+'\n  ],\n  "candidates": [\n'+block(candidates)+'\n  ]\n}\n',encoding="utf-8")
    print(f"{len(rows)} selected/benchmark records; {len(candidates)} validation candidate records: {OUTPUT}")

if __name__=="__main__":
    main()
