"""Observed power windows by prior strictly interior recorded work; not fatigue tests."""
from bisect import bisect_left, bisect_right
from collections import Counter
from math import isfinite
from cycling_observed.observed import candidates
from .activity_series import read_series
from .archived_timing import inspect_timing
from .archived_load import exclude_overlaps
from .archived_performance import unique_token
from .device_audit import alias, DISCIPLINES
from .models import Activity, ActivitySeries, DeviceCandidateIdentity

# Engineering reporting bands only, not fatigue thresholds.
BANDS=(0,500,1000,1500,2500)
DURATIONS=(300,1200)


def band_label(index):
    return str(BANDS[index])+"+" if index==len(BANDS)-1 else f"{BANDS[index]}-{BANDS[index+1]}"


def work_windows(series, durations=DURATIONS, bands=BANDS):
    """Stop at first absent core power; never carry a rolling effort over a pause."""
    intervals,_,_,_=candidates(series)
    records=series["records"]
    ts=[r["timestamp_utc_s"] for r in records]
    cumulative=0.
    prefix_seconds=0
    peaks={}
    gap=False
    for a,b in intervals:
        values=[]
        expected=a
        for row in records[bisect_left(ts,a):bisect_left(ts,b)]:
            p=row.get("power_w")
            if row["timestamp_utc_s"]!=expected or type(p) not in (int,float) or not isfinite(p) or p<0:
                break
            values.append(p)
            expected+=1
        prefix=[0.]
        for p in values:
            prefix.append(prefix[-1]+p)
        for n in durations:
            for i in range(len(values)-n+1):
                prior=(cumulative+prefix[i])/1000
                bucket=bisect_right(bands,prior)-1
                w=(prefix[i+n]-prefix[i])/n
                if w<=0:
                    continue
                key=(n,bucket)
                existing=peaks.get(key)
                if existing is None or w>existing["w"]:
                    peaks[key]={"w":w,"offset":a+i-series["start_utc_s"],"prior_core_kj":prior,
                                "windows":1+(existing["windows"] if existing else 0)}
                else:
                    existing["windows"]+=1
        cumulative+=prefix[-1]
        prefix_seconds+=len(values)
        if expected!=b:
            gap=True
            break
    return {"peaks":peaks,"prefix_core_seconds":prefix_seconds,"prefix_core_kj":cumulative/1000,
            "prefix_terminated_by_missing_power":gap}


def evidence(body,day):
    s=body["series"]
    t=inspect_timing(s)
    r={"day":day,"start":t["start"],"end":t["end"],
       "eligible":t["quality"]=="qualified_observed_windows" and t["cached_grid_agrees"]
       and t["local_date_agrees"] and not t["cross_local_date"] and s["local_date"]==day.isoformat()}
    if not r["eligible"]:
        return r
    meta=body["metadata"]
    disc=meta["discipline_candidate"]
    if disc not in DISCIPLINES:
        raise ValueError("invalid discipline")
    r.update(discipline=disc,power_id=unique_token(meta,"power"),has_power=bool(t["observed"].get("power_w")))
    if r["power_id"] and r["has_power"]:
        r.update(work_windows(s))
    return r


def audit_durability(user,key,as_of,*,include_values=False,include_review_dates=False):
    query=ActivitySeries.objects.filter(activity__user=user,activity__date__lt=as_of)
    rows=[]
    failed=0
    for pk,day in query.values_list("activity_id","activity__date").iterator():
        try:
            rows.append(evidence(read_series(user.pk,pk,key),day))
        except Exception:
            failed+=1
    exclude_overlaps(rows)
    registrations=set(DeviceCandidateIdentity.objects.filter(user=user,channel="power").values_list("candidate",flat=True))
    days=Counter(Activity.objects.filter(user=user,date__lt=as_of).values_list("date",flat=True))
    counts=Counter()
    groups={}
    handles={}
    for r in sorted(rows,key=lambda x:x["start"],reverse=True):
        counts["readable"]+=1
        if not r["eligible"] or r.get("overlap"):
            counts["excluded_temporal_or_overlap"]+=1
            continue
        if not r["has_power"]:
            counts["qualified_without_power"]+=1
            continue
        if not r["power_id"]:
            counts["qualified_power_without_unique_candidate"]+=1
            continue
        counts["qualified_power_with_unique_candidate"]+=1
        token=r["power_id"]
        handle=alias("power",token)
        if handle in handles and handles[handle]!=token:
            raise ValueError("alias collision")
        handles[handle]=token
        g=groups.setdefault((handle,r["discipline"]),{
            "candidate":handle,"discipline":r["discipline"],"candidate_identity_reviewed":token in registrations,
            "activities":0,"prefix_terminated_by_missing_power":0,"activities_with_no_positive_window":0,
            "activities_reaching_core_kj":{str(v):0 for v in BANDS[1:]},
            "durations":{str(n):{"bands":{band_label(i):{"activities":0,"positive_windows":0} for i in range(len(BANDS))},
                                  "same_activity_early_and_late":0} for n in DURATIONS}})
        g["activities"]+=1
        g["prefix_terminated_by_missing_power"]+=r["prefix_terminated_by_missing_power"]
        g["activities_with_no_positive_window"]+=not bool(r["peaks"])
        for v in BANDS[1:]:
            g["activities_reaching_core_kj"][str(v)]+=r["prefix_core_kj"]>=v
        for (n,i),p in r["peaks"].items():
            b=g["durations"][str(n)]["bands"][band_label(i)]
            b["activities"]+=1
            b["positive_windows"]+=p["windows"]
            if include_values:
                b["best_observed_w"]=max(b.get("best_observed_w",0),round(p["w"],2))
        for n in DURATIONS:
            early=r["peaks"].get((n,0))
            late=[p for (d,i),p in r["peaks"].items() if d==n and BANDS[i]>=1500
                  and early and p["offset"]>=early["offset"]+n]
            if not late:
                continue
            d=g["durations"][str(n)]
            d["same_activity_early_and_late"]+=1
            if include_review_dates and days[r["day"]]==1:
                refs=d.setdefault("recent_review_candidates",[])
                if len(refs)<3:
                    p=max(late,key=lambda x:x["w"])
                    refs.append({"date":r["day"].isoformat(),"early_offset_s":early["offset"],
                                 "late_offset_s":p["offset"],"duration_s":n,
                                 "late_prior_core_kj":round(p["prior_core_kj"],2)})
    return {"archived_closed":query.count(),"failed":failed,"counts":dict(counts),
            "candidate_groups":[v for _,v in sorted(groups.items())],
            "bands_core_kj_lower_bounds":list(BANDS),"durations_s":list(DURATIONS),
            "work_excludes_timer_boundaries_and_pauses":True,"not_total_prior_work":True,
            "stops_at_first_missing_core_power":True,"missing_samples_imputed":False,
            "peak_values_included":include_values,"review_dates_included":include_review_dates,
            "maximal_or_comparable_efforts_confirmed":False,"source_attribution_confirmed":False,
            "calendar_confirmed":False,"historical_mass_confirmed":False,
            "durability_measured":False,"physiological_validation":False,
            "automatic_training_decision":False,"learning_update":False,"private_samples_exported":False}
