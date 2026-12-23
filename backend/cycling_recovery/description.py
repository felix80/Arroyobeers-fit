"""Owner-reviewed descriptive recovery windows; no physiological readiness score."""
from statistics import median, quantiles
from datetime import timedelta
from math import isfinite
from cycling_engine.metrics import InputError,iso_date

STREAMS={"hrv":("overnight_hrv_ms",1,1000,"ms"),
         "sleep":("sleep_seconds",1,86400,"s"),
         "daily":("resting_hr_bpm",1,300,"bpm")}
SUBJECTIVE=("sleep","legs","stress","motivation")


def window(as_of):
    today=iso_date(as_of,"as_of")
    return [str(today-timedelta(days=i)) for i in range(28,0,-1)]


def valid(value,lo,hi):
    return type(value) in (float,int) and isfinite(value) and lo<=value<=hi


def compare(values,days,*,reviewed,unit):
    """Two disjoint closed intervals, never fill missing days. IQR/MAD describe spread."""
    recent=[values[d] for d in days[-7:] if d in values]
    prior=[values[d] for d in days[:-7] if d in values]
    latest=values.get(days[-1])
    ok=reviewed and len(recent)>=5 and len(prior)>=14 and latest is not None
    cover={"recent":len(recent),"baseline":len(prior),"latest_closed_day":latest is not None,
           "comparison_available":ok}
    result={"recent_median":None,"prior_median":None,"change":None,"prior_mad":None,
            "prior_middle_half":None,"latest_observed":latest,"unit":unit,"direction":None}
    if ok:
        a,b=median(recent),median(prior)
        q=quantiles(prior,n=4,method="inclusive")
        result.update(recent_median=round(a,3),prior_median=round(b,3),change=round(a-b,3),
                      prior_mad=round(median([abs(v-b) for v in prior]),3),
                      prior_middle_half=[round(q[0],3),round(q[2],3)],
                      direction="higher" if a>b else "lower" if a<b else "unchanged")
    return cover,result


def describe(report,as_of,context_reviewed):
    if type(context_reviewed) is not bool:
        raise InputError("explicit context review required")
    if report is None:return {"status":"no_current_snapshot","signals":[],"metrics":{},"coverage":{}}
    days=window(as_of)
    if report["as_of"]!=as_of or set(report["days"])!=set(days):raise InputError("invalid recovery window")
    out={"status":"descriptive_only","signals":[],"metrics":{},"coverage":{},
         "endpoint_status":{k:v["status"] for k,v in report["sources"].items()},
         "context_owner_reviewed":context_reviewed,"not_a_readiness_score":True}
    for stream,(key,lo,hi,unit) in STREAMS.items():
        values={};unknown_sleep=0
        source=report["sources"].get(stream,{})
        if source.get("status")=="parsed_candidate_schema":
            for day in days:
                row=report["days"][day].get(stream,{})
                if row.get("status")!="observed":continue
                m=row.get("metrics")
                if not isinstance(m,dict) or not valid(m.get(key),lo,hi):continue
                if stream=="sleep" and m.get("provider_window_confirmed") is not True:
                    unknown_sleep+=1
                    continue
                values[day]=m[key]
        coverage,metrics=compare(values,days,reviewed=context_reviewed,unit=unit)
        if stream=="sleep":
            coverage["observed_without_confirmed_window"]=unknown_sleep
        out["coverage"][stream]=coverage
        out["metrics"][stream]=metrics
        if not coverage["comparison_available"]:out["signals"].append(stream+"_coverage_or_context_missing")
    h=report["days"][days[-1]].get("hrv",{})
    if (report["sources"].get("hrv",{}).get("status")=="parsed_candidate_schema"
        and h.get("status")=="observed" and isinstance(h.get("metrics"),dict)
        and str(h["metrics"].get("provider_status","")).lower() in ("unbalanced","low","poor")):
        out["signals"].append("provider_hrv_status_requires_review")
    # Keep the older native contract but use exactly the same qualified data.
    hrv=out["metrics"]["hrv"]; count=out["coverage"]["hrv"]
    out["hrv_trend"]={"status":"descriptive_trend" if count["comparison_available"] else "context_or_coverage_missing",
        "hrv_recent_sample_count":count["recent"],"hrv_baseline_sample_count":count["baseline"],
        "recent_hrv_median_ms":hrv["recent_median"],"prior_hrv_median_ms":hrv["prior_median"],
        "recent_hrv_change_pct":round(100*hrv["change"]/hrv["prior_median"],3) if hrv["prior_median"] else None}
    return out


def subjective_history(rows,as_of):
    """Individual ordinal responses, not a validated questionnaire or a composite."""
    days=window(as_of)
    result={}
    for key in SUBJECTIVE:
        values={}
        seen=set()
        for row in rows:
            day=row["date"]
            if day not in days:continue
            if day in seen:raise InputError("duplicate subjective day")
            seen.add(day)
            v=row.get(key)
            if type(v) is int and 1<=v<=5:values[day]=v
        coverage,metrics=compare(values,days,reviewed=True,unit="ordinal_1_5")
        # No continuous spread interpretation on ordinal scores.
        metrics.pop("prior_mad");metrics.pop("prior_middle_half")
        result[key]={"coverage":coverage,"metrics":metrics}
    return result


def joint_indicators(recovery,subjective,today):
    """Describe directions independently. No readiness/fatigue index or causal inference."""
    watch=[];unknown=[]
    for stream in STREAMS:
        m=recovery.get("metrics",{}).get(stream,{})
        d=m.get("direction")
        if d is None:unknown.append("garmin_"+stream)
        elif stream=="hrv" and d!="unchanged":watch.append("hrv_changed")
        elif stream=="sleep" and d=="lower":watch.append("sleep_lower")
        elif stream=="daily" and d=="higher":watch.append("resting_hr_higher")
    for field in SUBJECTIVE:
        d=subjective[field]["metrics"]["direction"]
        if d is None:unknown.append("subjective_"+field)
        elif d=="lower":watch.append("subjective_"+field+"_lower")
        if today.get(field) in (1,2):watch.append("today_"+field+"_low_report")
    if "provider_hrv_status_requires_review" in recovery.get("signals",[]):
        watch.append("provider_hrv_status_requires_review")
    return {"status":"observations_require_review" if watch else "incomplete_context" if unknown else "descriptive_context_available",
            "observations":watch,"unknown":unknown,"no_concern_is_not_clearance":True,
            "fatigue_diagnosed":False,"readiness_score":None,"automatic_decision":False}
