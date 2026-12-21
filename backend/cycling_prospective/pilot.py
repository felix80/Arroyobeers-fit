"""Preregistered daily research evaluation; no clinical or operational authority."""
from datetime import timedelta
from math import ceil,fsum,isfinite,sqrt
from random import Random
from collections import Counter
from cycling_engine.metrics import InputError,iso_date
from cycling_learning.model import LOADS,OUTCOMES,ident
from . import archive as av

VERSION="0.27.0"
POINT_VERSION="0.25.0"
BASES=("persistence","recent_median","historical_median")
DAILY_OUTCOMES=("overnight_hrv_ms","sleep_seconds","resting_hr_bpm")
DAYS=90
GRACE=14
MIN_CAL=30
CAL_WINDOW=90
CUTOFF_HOUR=12
PROTOCOL={"version":VERSION,"point_version":POINT_VERSION,"days":DAYS,"grace_days":GRACE,"issue_before_local_hour":CUTOFF_HOUR,
          "calibration_window_days":CAL_WINDOW,"minimum_calibration_scores":MIN_CAL,"nominal_interval_coverage":.9,
          "minimum_matched_days":50,"minimum_calendar_matched_fraction":.7,"minimum_relative_mae_improvement":.05,
          "minimum_interval_days":30,"minimum_empirical_interval_coverage":.8,"block_days":7,"bootstrap_replicates":1000}

def group_key(lm,om,lc,oc):
    if lm not in LOADS or om not in DAILY_OUTCOMES:raise InputError("daily pilot metrics required")
    return [lm,om,ident(lc),ident(oc)]

def interval_for(rows,key,f,now):
    """Use only previously frozen and prospectively scored comparable point forecasts."""
    if f.get("forecast_version")!=POINT_VERSION or f.get("model") is None:return None
    d=iso_date(key[0],"target")
    valid={tuple(e["key"]) for e in rows if e["kind"]=="freeze" and e["forecast"].get("forecast_version")==POINT_VERSION}
    values=[]
    for e in rows:
        if e["kind"]!="score" or e["key"][1:]!=key[1:] or tuple(e["key"]) not in valid:continue
        day=iso_date(e["key"][0],"target")
        if not d-timedelta(days=CAL_WINDOW)<=day<d or av.parse_stamp(e["captured_at"])>=now:continue
        if e.get("point_version")!=POINT_VERSION:continue
        v=e["errors"].get("model")
        if isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>=0:values.append(v)
    n=len(values)
    if n<MIN_CAL:return None
    k=ceil((n+1)*.9)
    if k>n:return None
    q=sorted(values)[k-1]
    return {"method":"rolling_prior_absolute_errors","nominal_coverage":.9,"calibration_n":n,
            "lower":f["model"]-q,"upper":f["model"]+q,"guaranteed_coverage":False}

def mean(xs):return fsum(xs)/len(xs) if xs else None
def rounded(x):return None if x is None else round(x,5)

def block_interval(pairs,start):
    """Exploratory paired 7-calendar-day block bootstrap. Missing days not imputed."""
    groups={}
    for d,v in pairs:
        groups.setdefault((d-start).days//7,[]).append(v)
    blocks=list(groups.values())
    if len(blocks)<8 or len(pairs)<50:return None
    rng=Random(270029)
    estimates=[]
    for _ in range(1000):
        sampled=[blocks[rng.randrange(len(blocks))] for _ in blocks]
        estimates.append(fsum(v for b in sampled for v in b)/sum(map(len,sampled)))
    estimates.sort()
    return [rounded(estimates[24]),rounded(estimates[975])]

def drift(rows,end):
    recent=[e for d,e in rows if end-timedelta(days=13)<=d<=end]
    prev=[e for d,e in rows if end-timedelta(days=41)<=d<=end-timedelta(days=14)]
    out={"status":"insufficient_evidence","recent_n":len(recent),"previous_n":len(prev),"recent_mae":None,"previous_mae":None}
    if len(recent)<10 or len(prev)<20:return out
    a=mean([e["model"] for e in recent]);b=mean([e["model"] for e in prev])
    out.update(status="error_increase_review" if a>1.5*b and a>b else "no_error_increase_flag",
               recent_mae=rounded(a),previous_mae=rounded(b))
    return out

def evaluate(reg,rows,now,zone):
    group=reg["key"];start=iso_date(reg["start"],"start");end=start+timedelta(days=DAYS-1);deadline=end+timedelta(days=GRACE)
    today=now.astimezone(zone).date()
    # Do not silently drop today's eligible origins; evaluate only closed target days.
    last=min(end,today-timedelta(days=1));elapsed=max(0,(last-start).days+1)
    freezes={};scores={}
    registration_time=av.parse_stamp(reg["captured_at"])
    for e in rows:
        if e["kind"] not in ("freeze","score") or e["key"][1:]!=group:continue
        d=iso_date(e["key"][0],"target")
        dt=av.parse_stamp(e["captured_at"]);local=dt.astimezone(zone)
        if not start<=d<=last or dt<=registration_time or dt>now:continue
        if e["kind"]=="freeze":
            if local.date()!=d-timedelta(days=1):continue
            freezes[d]=e
        elif local.date()<=deadline:scores[d]=e
    late=wrong=issued=observed=abstain=issued_scored=abstain_scored=interval_issued=0;paired=[];timed_pairs=[];residuals=[];intervals=[];statuses=Counter()
    for d,e in sorted(freezes.items()):
        f=e["forecast"]
        if av.parse_stamp(e["captured_at"]).astimezone(zone).hour>=CUTOFF_HOUR:late+=1;continue
        if f.get("forecast_version")!=POINT_VERSION:wrong+=1;continue
        statuses[f["status"]]+=1
        if f["model"] is None:abstain+=1
        else:
            issued+=1
            if f.get("interval") is not None:interval_issued+=1
        s=scores.get(d)
        if s is None:continue
        observed+=1
        if f["model"] is None:abstain_scored+=1
        else:issued_scored+=1
        err=s["errors"]
        if f["model"] is None or s.get("point_version")!=POINT_VERSION or not all(k in err for k in ("model",)+BASES):continue
        paired.append((d,err));timed_pairs.append((d,err,av.parse_stamp(s["captured_at"]).astimezone(zone).date()))
        if "signed_model_error" in s:residuals.append(s["signed_model_error"])
        if s.get("interval_covered") is not None and f.get("interval") is not None:
            intervals.append((s["interval_covered"],f["interval"]["upper"]-f["interval"]["lower"]))
    n=len(paired);mae={k:mean([e[k] for _,e in paired]) for k in ("model",)+BASES}
    comparison={}
    for k in BASES:
        b=mae[k];m=mae["model"]
        comparison[k]={"relative_improvement":rounded((b-m)/b) if b else None,
                       "paired_mae_difference":rounded(b-m) if b is not None else None,
                       "exploratory_95pct_block_interval":block_interval([(d,e[k]-e["model"]) for d,e in paired],start)}
    cov=mean([int(v) for v,_ in intervals])
    # Reconstruct a daily monitoring trace using only scores captured by the
    # day following each window end; later scores do not backfill the trace.
    trace=Counter()
    for i in range(elapsed):
        review_end=start+timedelta(days=i)
        eligible=[(d,e) for d,e,c in timed_pairs if d<=review_end and c<=review_end+timedelta(days=1)]
        trace[drift(eligible,review_end)["status"]]+=1
    final=today>deadline
    criteria={"calendar_coverage":n>=50 and n>=.7*DAYS,
              "beats_each_baseline":all(mae[k] is not None and mae[k]>0 and mae["model"]<=.95*mae[k] for k in BASES),
              "paired_uncertainty":all(comparison[k]["exploratory_95pct_block_interval"] is not None and comparison[k]["exploratory_95pct_block_interval"][0]>0 for k in BASES),
              "interval_coverage":len(intervals)>=30 and cov>=.8}
    # Deliberately never authorize action, even if all exploratory criteria met.
    status="collecting_or_followup" if not final else "candidate_for_supervised_review" if all(criteria.values()) else "criteria_not_met"
    return {"protocol_version":VERSION,"status":status,"load_metric":group[0],"outcome_metric":group[1],
      "planned_days":DAYS,"closed_target_days":elapsed,"registered_days":len(freezes),"missing_registrations":elapsed-len(freezes),
      "late_issues":late,"version_exclusions":wrong,"abstentions":abstain,"issued":issued,"eligible_issued_or_abstained_with_outcome":observed,
      "issued_with_outcome":issued_scored,"issued_without_outcome":issued-issued_scored,"abstentions_with_outcome":abstain_scored,
      "matched_days":n,"statuses":dict(statuses),"calendar_matched_fraction":rounded(n/elapsed) if elapsed else None,
      "mae":{k:rounded(v) for k,v in mae.items()},
      "signed_error_mean":rounded(mean(residuals)),"signed_error_n":len(residuals),
      "model_rmse":rounded(sqrt(mean([e["model"]**2 for _,e in paired]))) if paired else None,
      "comparison":comparison,"intervals":{"issued":interval_issued,"scored":len(intervals),"empirical_coverage":rounded(cov),
        "mean_width":rounded(mean([w for _,w in intervals])),"nominal_not_guaranteed":.9},
      "error_drift":drift(paired,last),"historical_monitoring_counts":dict(trace),"criteria":criteria,"final_calendar_closed":final,
      "physiological_validation":False,"automatic_training_decision":False,"deployment_authorized":False}
