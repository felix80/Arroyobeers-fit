"""Summaries of observed load and reference scenarios from private FIT evidence."""
from bisect import bisect_right
from datetime import timedelta
from collections import Counter
from math import fsum
from .archived_quality import cached_evidence
from .archived_load import exclude_overlaps
from .models import Activity, ActivitySeries, FTPRecord, Workout
from .device_audit import alias
from .physiology_review import reference_status
from cycling_physiology.archived_metrics import power_scenario, hr_scenario, session_rpe


def grouped_curves(rows):
    groups={}
    for r in rows:
        sensor=r["candidates"]["power"]
        if sensor["status"]!="single_candidate" or len(sensor["tokens"])!=1:
            continue
        token=sensor["tokens"][0]
        peaks=r["physiology"]["power_duration_w"]
        if not peaks:
            continue
        g=groups.setdefault((alias("power",token),r["discipline"]),{"activities":0,"peaks":{}})
        g["activities"]+=1
        for n,w in peaks.items():
            p=g["peaks"].setdefault(n,{"activities":0,"best_observed_w":0})
            p["activities"]+=1
            p["best_observed_w"]=max(p["best_observed_w"],round(w,2))
    return [{"candidate":name,"discipline":discipline,**g} for (name,discipline),g in sorted(groups.items())]


def summarize(rows, recorded_days, rpes, as_of, days):
    start=as_of-timedelta(days=days)
    selected=[r for r in rows if start<=r["day"]<as_of]
    total=[d for d in recorded_days if start<=d<as_of]
    qualified=[r for r in selected if not r.get("overlap") and r["quality"]=="qualified" and r["physiology"]]
    metrics=[r["physiology"] for r in qualified]
    powers=[m for m in metrics if m["power_seconds"]]
    scopes=Counter(m["scope"] for m in metrics)
    def scenario(key, field, kind):
        vals=[]
        for r in qualified:
            m=r["physiology"]
            result=power_scenario(m,r[key]) if kind=="power" else hr_scenario(m,r[key])
            if result is not None:
                vals.append(result)
        return {"activities":len(vals),"exact_active_grid_activities":sum(v["exact_active_grid"] for v in vals),
                "sum":round(fsum(v[field] for v in vals),2) if vals else None}
    rated=[v for d,v in rpes if start<=d<as_of]
    return {"activity_rows":len(total),"days_without_record_unknown":days-len(set(total)),
            "cached_or_readable_archives":len(selected),"qualified_nonoverlapping":len(qualified),
            "scopes":dict(scopes),"power_activities":len(powers),
            "power_observed_seconds":sum(m["power_seconds"] for m in metrics),
            "hr_observed_seconds":sum(m["hr_seconds"] for m in metrics),
            "observed_work_kj":round(fsum(m["observed_work_kj"] for m in powers),2) if powers else None,
            "activities_with_observed_np":sum(m["np_observed_w"] is not None for m in metrics),
            "activities_complete_power":sum(m["power_complete"] for m in metrics),
            "activities_complete_hr":sum(m["hr_complete"] for m in metrics),
            "power_curves_by_metadata_candidate":grouped_curves(qualified),
            "tss_recorded_ftp_scenario":scenario("ftp_candidate","tss","power"),
            "tss_dated_ftp_scenario":scenario("dated_ftp","tss","power"),
            "trimp_recorded_hrmax_scenario":scenario("hrmax_candidate","trimp","hr"),
            "srpe_reported":{"activities":len(rated),"sum":round(fsum(rated),2) if rated else None},
            "verified_calendar_days":0,"complete_daily_load":False,
            "ctl_atl_tsb":None}


def report(user,key,as_of,*,write_cache=False,cached_only=False,days=365):
    start=as_of-timedelta(days=days)
    activities=Activity.objects.filter(user=user,date__gte=start,date__lt=as_of).exclude(source="demo")
    dates=list(activities.values_list("date",flat=True))
    archives=ActivitySeries.objects.filter(activity__in=activities).select_related("activity")
    history=list(FTPRecord.objects.filter(user=user,date__lt=as_of).order_by("date").values_list("date","watts"))
    history_dates=[d for d,_ in history]
    rows=[]
    counts=Counter()
    for row in archives.iterator(chunk_size=2):
        try:
            r,hit=cached_evidence(row,key,write_cache=write_cache,cached_only=cached_only)
            if r is None:
                counts["not_cached"]+=1
                continue
            r["day"]=day=row.activity.date
            i=bisect_right(history_dates,day)-1
            r["dated_ftp"]=history[i][1] if i>=0 and (day-history[i][0]).days<=180 else None
            rows.append(r)
            counts["cache_hits" if hit else "computed"]+=1
        except (ValueError,TypeError,KeyError,OSError,OverflowError,ActivitySeries.DoesNotExist):
            counts["failed"]+=1
    exclude_overlaps(rows)
    rpes=[]
    rated=Workout.objects.filter(user=user,completed=True,linked_activity__in=activities,
                                 actual_minutes__isnull=False,rpe__isnull=False)
    for d,actual,rpe,linked_day in rated.values_list("date","actual_minutes","rpe","linked_activity__date"):
        value=session_rpe(actual,rpe)
        if d==linked_day and value is not None:
            rpes.append((d,value))
    windows={str(n):summarize(rows,dates,rpes,as_of,n) for n in (7,30,90,365) if n<=days}
    if days>365 and dates:
        windows["all_recorded_within_limit"]=summarize(rows,dates,rpes,as_of,(as_of-min(dates)).days)
    return {"version":1,"archived":archives.count(),"readable":len(rows),
            "cache_hits":counts["cache_hits"],"computed":counts["computed"],
            "not_cached":counts["not_cached"],"failed":counts["failed"],
            "windows":windows,
            "performance_review":{"references":reference_status(user,as_of),
                "critical_power":{"status":"reviewed_protocol_required","cp_w":None,"w_prime_j":None},
                "observed_peaks_are_not_maximal_tests":True,
                "drift":{"status":"reviewed_steady_window_required"},
                "durability":{"status":"reviewed_comparable_efforts_required"},
                "automatic_reference_update":False},
            "scope_note":"Exact active grid or strictly interior qualified windows. Pauses and gaps never bridged.",
            "recorded_and_dated_reference_scenarios_only":True,
            "historical_calibration_confirmed":False,"sample_source_confirmed":False,
            "missing_samples_filled":False,"calendar_confirmed":False,
            "loads_combined":False,"automatic_decision":False,"private_samples_exported":False}
