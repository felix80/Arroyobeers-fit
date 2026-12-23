"""Small individualized time-series research model. No medical or training decision."""
from datetime import timedelta
from statistics import median
from math import fsum,sqrt,ceil,isfinite
from cycling_engine.metrics import InputError,obj,arr,boolean,number,iso_date
from garmin_ingest.store import owner
from cycling_adaptive.adaptive import digest

VERSION="0.19.1"
LOADS={"duration_minutes":1440,"power_tss":10000,"edwards_trimp":10000,"srpe_load":100000,"work_kj":100000}
OUTCOMES={"overnight_hrv_ms":(1,1000),"sleep_seconds":(1,86400),"resting_hr_bpm":(1,300),
          "test_power_w":(1,3000),"test_submax_hr_bpm":(1,300)}
FEATURES=("prior_day_load","prior_days_2_to_7_mean_load","prior_days_8_to_28_mean_load","last_available_outcome")
MIN_TRAIN=24
MIN_TEST=12
ALPHA=5.0
MAX_HISTORY=365
def exact(d,fields,name):
    d=obj(d,name)
    if set(d)!=set(fields.split()):raise InputError(name+": unexpected/missing fields")
    return d
def ident(x):
    if not isinstance(x,str) or not x.strip() or len(x)>150:raise InputError("invalid context")
    return x
def dates(start,end):
    return [start+timedelta(days=i) for i in range((end-start).days+1)]
def parse(payload,uid):
    p=exact(payload,"owner_id as_of load_metric outcome_metric load_context outcome_context origin context_reviewed availability_reviewed loads outcomes","learning payload")
    if owner(p["owner_id"])!=uid:raise InputError("foreign learning payload")
    asof=iso_date(p["as_of"],"as_of");first=asof-timedelta(days=MAX_HISTORY);lm=p["load_metric"];om=p["outcome_metric"]
    if lm not in LOADS or om not in OUTCOMES:raise InputError("unsupported metric")
    lc,oc=ident(p["load_context"]),ident(p["outcome_context"])
    origin=p["origin"]
    if origin not in ("synthetic","historical_reconstructed","timestamped_archive"):raise InputError("invalid origin")
    for flag in ("context_reviewed","availability_reviewed"):boolean(p[flag],flag)
    l={};o={}
    load_rows=arr(p["loads"],"loads");outcome_rows=arr(p["outcomes"],"outcomes")
    if len(load_rows)>MAX_HISTORY or len(outcome_rows)>MAX_HISTORY:raise InputError("history limit")
    for raw in load_rows:
        r=exact(raw,"date known_on status value context","load day")
        d=iso_date(r["date"],"date");k=iso_date(r["known_on"],"known_on")
        if not first<=d<k<=asof or d in l:raise InputError("invalid load calendar, duplicate or unavailable observation")
        status=r["status"]
        if status not in ("complete","rest","unknown"):raise InputError("invalid load status")
        if status=="unknown":
            if r["value"] is not None:raise InputError("unknown load must be null")
            val=None
        else:
            val=number(r["value"],"load",maximum=LOADS[lm])
            if (status=="rest" and val!=0) or (status=="complete" and lm=="duration_minutes" and not val):raise InputError("rest or duration contradiction")
        context=ident(r["context"])
        l[d]=(k,val if context==lc else None)
    lo,hi=OUTCOMES[om]
    for raw in outcome_rows:
        r=exact(raw,"date known_on value context comparable_reviewed","outcome")
        d=iso_date(r["date"],"date");k=iso_date(r["known_on"],"known_on")
        if not first<=d<k<=asof or d in o:raise InputError("invalid outcome calendar, duplicate or unavailable observation")
        comparable=boolean(r["comparable_reviewed"],"comparable")
        v=number(r["value"],"outcome",minimum=lo,maximum=hi)
        context=ident(r["context"])
        if comparable and context==oc:o[d]=(k,v)
        else:o[d]=(k,None)
    if len(l)>MAX_HISTORY or len(o)>MAX_HISTORY:raise InputError("history limit")
    return p,asof,l,o

def feature(day,loads,outcomes,max_gap):
    # All prior 28 calendar days must be known, in the same context, before origin.
    vals=[]
    for offset in range(1,29):
        r=loads.get(day-timedelta(days=offset))
        if r is None or r[0]>day or r[1] is None:return None
        vals.append(r[1])
    all_prior=sorted((d,r[1]) for d,r in outcomes.items() if d<day and r[0]<=day and r[1] is not None)
    if not all_prior or (day-all_prior[-1][0]).days>max_gap:return None
    prior=[(d,v) for d,v in all_prior if (day-d).days<=max_gap]
    x=[vals[0],fsum(vals[1:7])/6,fsum(vals[7:28])/21,prior[-1][1]]
    # Both comparators see the same origin and same available outcomes.
    return x,prior[-1][1],median([v for _,v in prior[-7:]]),median([v for _,v in all_prior])

def solve(matrix,rhs):
    """Gaussian elimination with pivoting on a tiny positive-definite ridge system."""
    a=[list(row)+[rhs[i]] for i,row in enumerate(matrix)];n=len(a)
    for i in range(n):
        pivot=max(range(i,n),key=lambda j:abs(a[j][i]));a[i],a[pivot]=a[pivot],a[i]
        p=a[i][i]
        if abs(p)<1e-12:raise InputError("singular model")
        a[i]=[v/p for v in a[i]]
        for j in range(n):
            if j==i:continue
            f=a[j][i];a[j]=[v-f*w for v,w in zip(a[j],a[i])]
    return [r[-1] for r in a]
def fit(rows):
    n=len(rows);m=len(FEATURES);xs=[r[2] for r in rows];ys=[r[3] for r in rows]
    means=[fsum(x[i] for x in xs)/n for i in range(m)]
    scales=[sqrt(fsum((x[i]-means[i])**2 for x in xs)/n) for i in range(m)]
    scales=[s if s>1e-9 else 1. for s in scales]
    zs=[[(v-means[i])/scales[i] for i,v in enumerate(x)] for x in xs]
    my=fsum(ys)/n
    matrix=[[fsum(z[i]*z[j] for z in zs)+(ALPHA if i==j else 0) for j in range(m)] for i in range(m)]
    rhs=[fsum(z[i]*(y-my) for z,y in zip(zs,ys)) for i in range(m)]
    return {"means":means,"scales":scales,"coefficients":solve(matrix,rhs),"intercept":my,
            "ranges":[(min(x[i] for x in xs),max(x[i] for x in xs)) for i in range(m)],
            "target_range":[min(ys),max(ys)]}
def predict(m,x):
    if any(v<lo-1e-8 or v>hi+1e-8 for v,(lo,hi) in zip(x,m["ranges"])):return None
    result=m["intercept"]+fsum(b*(v-mu)/s for b,v,mu,s in zip(m["coefficients"],x,m["means"],m["scales"]))
    # Reject extrapolation of target as well. Never silently clip.
    if not isfinite(result) or not m["target_range"][0]-1e-8<=result<=m["target_range"][1]+1e-8:return None
    return result
def rd_recent(v):
    return round(v,4) if v is not None else None

def q90(v):
    return sorted(v)[ceil(.9*len(v))-1]
def evaluate_individual(payload,expected_user_id,*,training_owner_id,consented=False):
    """Trusted backend only; no cross-athlete model, prediction is research only."""
    uid=owner(expected_user_id)
    if owner(training_owner_id)!=uid or consented is not True:raise InputError("owner and specific learning consent required")
    p,asof,l,o=parse(payload,uid)
    result={"version":VERSION,"as_of":str(asof),"origin":p["origin"],"load_metric":p["load_metric"],"outcome_metric":p["outcome_metric"],
      "model":"fixed_ridge_with_persistence_feature","features":list(FEATURES),"status":"insufficient_evidence","reasons":[],
      "coverage":{"load_days_usable":sum(v[1] is not None for v in l.values()),"outcomes_usable":sum(v[1] is not None for v in o.values())},
      "validation":None,"experimental_estimate":None,"automatic_training_decision":False,"physiological_validation":False,
      "not_causal":True,"no_training_recommendation":True,"references":["P21-BUSSO","P21-ROLLING"]}
    def done():
        result["input_fingerprint"]=digest(p)
        return result
    if not p["context_reviewed"] or not p["availability_reviewed"]:
        result["reasons"].append("comparability_or_availability_not_reviewed");return done()
    maxgap=14 if p["outcome_metric"].startswith("test_") else 3
    rows=[]
    for d,(known,y) in sorted(o.items()):
        if y is None:continue
        f=feature(d,l,o,maxgap)
        if f is not None:rows.append((d,known,f[0],y,f[1],f[2],f[3]))
    result["coverage"]["eligible_historical_observations"]=len(rows)
    possible=0;errors=[];last_errors=[];median_errors=[];historical_errors=[];used=[];candidate_days=[]
    for r in rows:
        day=r[0];training=[v for v in rows if v[0]<day and v[1]<=day]
        if len(training)<MIN_TRAIN:continue
        possible+=1;candidate_days.append(day)
        pred=predict(fit(training),r[2])
        if pred is None:continue
        errors.append(abs(pred-r[3]));last_errors.append(abs(r[4]-r[3]));median_errors.append(abs(r[5]-r[3]));historical_errors.append(abs(r[6]-r[3]));used.append(day)
    n=len(errors);rate=n/possible if possible else 0
    mae=fsum(errors)/n if n else None;last=fsum(last_errors)/n if n else None;med=fsum(median_errors)/n if n else None
    hist=fsum(historical_errors)/n if n else None
    best=min(last,med,hist) if n else None
    # Same test origins for all baselines; model must cover most origins and improve all three.
    better=n>=MIN_TEST and rate>=.7 and best is not None and best>1e-9 and mae<=.95*best
    result["validation"]={"method":"chronological_rolling_origin_fixed_hyperparameters","minimum_training_observations":MIN_TRAIN,
      "candidate_test_origins":possible,"scored_origins":n,"out_of_range_origins":possible-n,"scored_fraction":round(rate,4),
      "mae_model":round(mae,4) if n else None,"mae_persistence":round(last,4) if n else None,"mae_recent_median":round(med,4) if n else None,"mae_historical_median":round(hist,4) if n else None,
      "better_than_all_baselines_under_operational_rule":better,"absolute_error_p90":round(q90(errors),4) if n>=MIN_TEST else None,
      "first_scored_origin":str(used[0]) if n else None,"last_scored_origin":str(used[-1]) if n else None}
    # A global historical average can conceal a recent regime change.
    # This additional gate is conservative engineering policy, not physiology.
    recent_start=asof-timedelta(days=28)
    recent_candidates=sum(d>=recent_start for d in candidate_days)
    recent_indices=[i for i,d in enumerate(used) if d>=recent_start]
    rn=len(recent_indices)
    recent_rate=rn/recent_candidates if recent_candidates else 0
    recent_maes=[fsum(values[i] for i in recent_indices)/rn if rn else None
                 for values in (errors,last_errors,median_errors,historical_errors)]
    recent_best=min(recent_maes[1:]) if rn else None
    recent_better=rn>=8 and recent_rate>=.7 and recent_best is not None and recent_best>1e-9 and recent_maes[0]<=.95*recent_best
    result["validation"]["recent_28_days"]={"candidate_origins":recent_candidates,"scored_origins":rn,
        "scored_fraction":round(recent_rate,4),"mae_model":rd_recent(recent_maes[0]),
        "mae_persistence":rd_recent(recent_maes[1]),"mae_recent_median":rd_recent(recent_maes[2]),
        "mae_historical_median":rd_recent(recent_maes[3]),"passes_recent_guard":recent_better}
    if n<MIN_TEST or rate<.7:result["reasons"].append("insufficient_rolling_validation_or_coverage")
    elif not better:result["status"]="baseline_not_beaten";result["reasons"].append("no_reliable_improvement_over_simple_baselines")
    else:result["status"]="retrospective_model_candidate"
    if not better:return done()
    # A model that passed on old measurements may no longer be relevant now.
    if (asof-used[-1]).days>maxgap+7:
        result["reasons"].append("validation_stale");return done()
    if p["origin"]=="historical_reconstructed":
        result["reasons"].append("reconstructed_history_not_a_point_in_time_archive");return done()
    f=feature(asof,l,o,maxgap)
    if f is None:result["reasons"].append("current_features_missing_or_stale");return done()
    pred=predict(fit(rows),f[0])
    if pred is None:result["reasons"].append("current_features_or_estimate_outside_training_range");return done()
    if not recent_better:
        result["reasons"].append("recent_validation_not_sufficient_or_baselines_not_beaten");return done()
    result["status"]="experimental_estimate_available"
    result["experimental_estimate"]={"value":round(pred,4),"persistence_baseline":round(f[1],4),"recent_median_baseline":round(f[2],4),"historical_median_baseline":round(f[3],4),
      "historical_absolute_error_p90":round(q90(errors),4),"not_a_prediction_interval":True,
      "for_measurement_on":str(asof),"not_a_recommendation":True}
    return done()
