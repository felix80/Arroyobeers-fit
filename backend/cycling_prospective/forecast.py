"""One-day-ahead research forecasts using strictly available archived observations."""
from datetime import timedelta
from statistics import median
from math import fsum
from cycling_learning.model import parse,fit,predict,MIN_TRAIN,MIN_TEST
from cycling_engine.metrics import InputError

def origin_features(target,loads,outcomes,maxgap):
    origin=target-timedelta(days=1)
    recent=sorted((d,v) for d,(known,v) in outcomes.items() if d<origin and known<=origin and v is not None)
    if not recent or (origin-recent[-1][0]).days>maxgap:return None,None
    prior=[v for d,v in recent if (origin-d).days<=maxgap]
    bases={"persistence":recent[-1][1],"recent_median":median(prior[-7:]),"historical_median":median([v for _,v in recent])}
    vals=[]
    # Load day target-3 is the newest that can be captured after closure
    # and become eligible (next local day) by issue day target-1.
    for offset in range(3,31):
        r=loads.get(target-timedelta(days=offset))
        if r is None or r[0]>origin or r[1] is None:return None,bases
        vals.append(r[1])
    return [vals[0],fsum(vals[1:7])/6,fsum(vals[7:])/21,bases["persistence"]],bases

def forecast(payload,uid):
    p,issue,loads,outcomes=parse(payload,uid)
    if p["origin"]!="timestamped_archive":raise InputError("timestamped archive required")
    target=issue+timedelta(days=1)
    result={"forecast_version":"0.25.0","issue_date":str(issue),"target_date":str(target),"status":"insufficient_evidence","model":None,"baselines":None,
            "validation_scored":0,"validation_candidates":0,"not_training_decision":True}
    if not p["context_reviewed"] or not p["availability_reviewed"]:return result
    gap=14 if p["outcome_metric"].startswith("test_") else 3
    x,bases=origin_features(target,loads,outcomes,gap);result["baselines"]=bases
    rows=[]
    for d,(known,y) in sorted(outcomes.items()):
        if y is None:continue
        f,b=origin_features(d,loads,outcomes,gap)
        if f is not None:rows.append((d,known,f,y,b))
    errors=[];comps={k:[] for k in ("persistence","recent_median","historical_median")};possible=0
    for d,known,f,y,b in rows:
        cutoff=d-timedelta(days=1)
        train=[r for r in rows if r[0]<d and r[1]<=cutoff]
        if len(train)<MIN_TRAIN:continue
        possible+=1
        pred=predict(fit(train),f)
        if pred is None:continue
        errors.append(abs(pred-y))
        for k in comps:comps[k].append(abs(b[k]-y))
    n=len(errors);result.update(validation_scored=n,validation_candidates=possible)
    if n<MIN_TEST or n/possible<.7:return result
    mae=fsum(errors)/n;best=min(fsum(v)/n for v in comps.values())
    if best<=1e-9 or mae>.95*best:
        result["status"]="baseline_not_beaten";return result
    if x is None:
        result["status"]="current_features_missing";return result
    pred=predict(fit(rows),x)
    if pred is None:
        result["status"]="out_of_range";return result
    result.update(status="experimental_forecast",model=round(pred,4))
    return result
