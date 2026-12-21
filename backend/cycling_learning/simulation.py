"""Known synthetic data-generating processes, not models of real biology."""
from datetime import date,timedelta
from random import Random
from collections import Counter
from .model import evaluate_individual
DAY=date(2026,12,20)
def fixture(i=0,kind="signal",n=180):
    rng=Random(9123+i);uid=i+1
    ds=[DAY-timedelta(days=k) for k in range(n,0,-1)]
    # Discrete, repeated exposure values and a deliberately learnable toy response.
    load=[rng.choice([0,30,60,90,120]) for _ in ds]
    lm=("duration_minutes","power_tss","edwards_trimp","srpe_load","work_kj")[i%5]
    om=("overnight_hrv_ms","sleep_seconds","resting_hr_bpm","test_power_w","test_submax_hr_bpm")[i%5]
    base,scale={"overnight_hrv_ms":(50,.1),"sleep_seconds":(26000,20),"resting_hr_bpm":(60,.06),
                "test_power_w":(250,.2),"test_submax_hr_bpm":(140,.1)}[om]
    rows=[];out=[]
    for j,d in enumerate(ds):
        rows.append({"date":str(d),"known_on":str(d+timedelta(days=1)),"status":"rest" if load[j]==0 else "complete","value":load[j],"context":"synthetic-load"})
        if om.startswith("test_") and j%2:continue
        if kind=="constant":y=base
        elif kind=="noise":y=base+scale*rng.uniform(-65,65)
        else:y=base+scale*((load[j-1] if j else 60)-60+rng.uniform(-2,2))
        out.append({"date":str(d),"known_on":str(d+timedelta(days=1)),"value":y,"context":"synthetic-measurement","comparable_reviewed":True})
    return {"owner_id":uid,"as_of":str(DAY),"load_metric":lm,"outcome_metric":om,"load_context":"synthetic-load","outcome_context":"synthetic-measurement",
            "origin":"synthetic","context_reviewed":True,"availability_reviewed":True,"loads":rows,"outcomes":out}
def run():
    counts={};groups={};violations=[]
    for group in ("signal","noise","constant","short"):
        stats=Counter();improved=0;estimates=0
        for i in range(20):
            p=fixture(i,group if group!="short" else "signal",n=45 if group=="short" else 180)
            r=evaluate_individual(p,i+1,training_owner_id=i+1,consented=True);stats[r["status"]]+=1
            if (r.get("validation") or {}).get("better_than_all_baselines_under_operational_rule"):improved+=1
            if r["experimental_estimate"] is not None:estimates+=1
            if r["automatic_training_decision"] or (group in ("constant","short") and r["experimental_estimate"] is not None):
                violations.append({"group":group,"profile":i})
        groups[group]={"statuses":dict(stats),"improved_all_baselines":improved,"experimental_estimates":estimates}
    return {"synthetic_only":True,"profiles":20,"cases":80,"groups":groups,"violations":violations,"physiological_validation":False}
if __name__=="__main__":
    import json
    r=run();print(json.dumps(r,indent=2));raise SystemExit(bool(r["violations"]))
