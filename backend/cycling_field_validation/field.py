"""Aggregate field pilot. Historical intensity is explicitly a reference scenario."""
from collections import Counter
from datetime import datetime, timezone, timedelta
from statistics import median
from hashlib import sha256
from secrets import token_bytes
from bisect import bisect_left
from zoneinfo import ZoneInfo
from cycling_engine.metrics import InputError, number, iso_date, classify_power
from cycling_longitudinal.pilot import dates90, audit, metric, CHANNELS, collect_wellness, collect_activity_files
from garmin_ingest import decode
from garmin_ingest.store import owner
from garmin_recovery.metadata import extract_fit_metadata
from cycling_observed.observed import inspect_activity, candidates

VERSION="0.22.0"
def reference_samples(s,ftp,hrmax):
    """Count only records in strict interior intervals, no interpolation."""
    intervals,_,_,_=candidates(s)
    records=s["records"]; ts=[r["timestamp_utc_s"] for r in records]
    power=Counter(); pulse=Counter(); watts=0.; core=0
    for a,b in intervals:
        core+=b-a
        for row in records[bisect_left(ts,a):bisect_left(ts,b)]:
            p=row.get("power_w"); h=row.get("hr_bpm")
            if p is not None:
                power[classify_power(p,ftp)]+=1;watts+=p
            if h is not None and h>0:
                x=h/hrmax
                band="above_reference" if x>1 else "below_50pct" if x<.5 else "H1" if x<.6 else "H2" if x<.7 else "H3" if x<.8 else "H4" if x<.9 else "H5"
                pulse[band]+=1
    return {"core_seconds":core,"power":power,"pulse":pulse,"observed_watt_seconds":watts}

def baseline(wellness,dates,values=False):
    if set(wellness["days"])!=set(dates):raise InputError("wellness calendar mismatch")
    out={}
    for stream in CHANNELS:
        left=[metric(wellness["days"][d].get(stream,{}),stream) for d in dates[-28:-7]]
        right=[metric(wellness["days"][d].get(stream,{}),stream) for d in dates[-7:]]
        a=[x for x in left if x is not None];b=[x for x in right if x is not None]
        sufficient=len(a)>=14 and len(b)>=5
        row={"baseline_21_usable":len(a),"recent_7_usable":len(b),"coverage_guard_met":sufficient}
        if values:
            factor=3600 if stream=="sleep" else 1
            row.update(unit="h" if stream=="sleep" else "ms" if stream=="hrv" else "bpm",
                       baseline_median=round(median(a)/factor,3) if sufficient else None,
                       recent_median=round(median(b)/factor,3) if sufficient else None)
        out[stream]=row
    return {"channels":out,"descriptive_only":True,"device_context_reviewed":False,"not_readiness_score":True}

def run(raws,wellness,as_of,zone,ftp,hrmax,*,include_recovery_summary=False,uid=1):
    ftp=number(ftp,"reference FTP",minimum=1,maximum=3000);hrmax=number(hrmax,"reference HRmax",minimum=1,maximum=300)
    ds=dates90(as_of);tz=ZoneInfo(zone);uid=owner(uid)
    if set(wellness["days"])!=set(ds) or type(include_recovery_summary) is not bool:raise InputError("invalid wellness calendar or export flag")
    days={d:{"minutes":0.,"count":0,"cross_boundary":False,"timing_review":False,"samples":[]} for d in ds}
    counts=Counter();grid=Counter();issues=Counter();laps=Counter();quality=Counter();review_reasons=Counter()
    config={k:Counter() for k in ("configured_ftp_w","session_threshold_power_w","configured_hrmax_bpm","profile_biking_hrmax_bpm","configured_threshold_hr_bpm")}
    sensor={"power":Counter(),"hr":Counter()};ftp_match=Counter();metadata_fail=0;seen=set();starts=set();budget=0
    pseudo=token_bytes(32)
    for raw in raws:
        counts["received"]+=1
        if counts["received"]>300:raise InputError("activity limit")
        if not isinstance(raw,bytes):counts["rejected"]+=1;continue
        digest=sha256(raw).digest()
        if digest in seen:counts["duplicates"]+=1;continue
        seen.add(digest)
        try:s=decode(raw,zone)
        except (InputError,ValueError,TypeError):counts["rejected"]+=1;continue
        counts["decoded"]+=1
        budget+=len(s["records"])+int(s["elapsed_seconds"])
        if budget>2_000_000:raise InputError("request sample budget exceeded")
        d=s["local_date"]
        if d not in days:counts["outside_window"]+=1;continue
        end=datetime.fromtimestamp(s["start_utc_s"]+s["elapsed_seconds"]-.001,timezone.utc).astimezone(tz).date()
        if str(end)!=d:
            counts["cross_boundary"]+=1;day=iso_date(d,"day")
            while day<=end:
                if str(day) in days:days[str(day)]["cross_boundary"]=True
                day+=timedelta(days=1)
            continue
        if s["start_utc_s"] in starts:
            counts["same_start_conflict"]+=1;days[d]["timing_review"]=True;continue
        starts.add(s["start_utc_s"]);counts["within_window"]+=1
        day=days[d];day["count"]+=1;day["minutes"]+=s["timer_seconds"]/60
        r=inspect_activity(s)
        grid[r["grid_status"]]+=1;issues.update(r["grid_issues"]);laps[r["lap_check"]["status"]]+=1;quality[r["quality"]]+=1
        try:m=extract_fit_metadata(raw,uid,pseudo)
        except (InputError,TypeError,ValueError):metadata_fail+=1
        else:
            c=m["recorded_config"]
            for k in config:config[k][c[k]["status"]]+=1
            a,b=c["configured_ftp_w"],c["session_threshold_power_w"]
            if "conflicting" in (a["status"],b["status"]):ftp_match["field_conflict"]+=1
            elif a["value"] is not None and b["value"] is not None and a["value"]!=b["value"]:ftp_match["field_conflict"]+=1
            else:
                x=a["value"] if a["value"] is not None else b["value"]
                ftp_match["missing" if x is None else "matches_reference" if x==ftp else "differs_from_reference"]+=1
            for k in sensor:sensor[k][m["device_candidates"][k]["status"]]+=1
        if r["quality"]!="qualified_observed_windows":
            counts["timing_review"]+=1;day["timing_review"]=True
            for issue in r["grid_issues"]:review_reasons["grid:"+issue]+=1
            if r["lap_check"]["status"]=="summary_disagreement":review_reasons["lap:summary_disagreement"]+=1
            _,top,_,_=candidates(s)
            if top!="paired":review_reasons["topology:"+top]+=1
            if not r["grid_issues"] and r["lap_check"]["status"]!="summary_disagreement" and top=="paired":review_reasons["other_temporal_review"]+=1
            continue
        day["samples"].append(reference_samples(s,ftp,hrmax))
    usable={d for d in ds if not days[d]["timing_review"] and not days[d]["cross_boundary"]}
    power=Counter();pulse=Counter();core=0;sample_sessions=0;watts=0.
    for d in ds:
        if d not in usable:continue
        for rr in days[d]["samples"]:
            sample_sessions+=1;power.update(rr["power"]);pulse.update(rr["pulse"]);core+=rr["core_seconds"];watts+=rr["observed_watt_seconds"]
    # Candidate associations: no zero-filled absent days; no correlation until calendar/context review.
    candidates_out={}
    for stream in CHANNELS:
        result={}
        for lag in (1,7):
            observed=power_pairs=pulse_pairs=0
            for i,d in enumerate(ds):
                if i<lag or metric(wellness["days"][d].get(stream,{}),stream) is None:continue
                prior=ds[i-lag:i]
                if not all(p in usable for p in prior):continue
                if not any(days[p]["count"] for p in prior):continue
                observed+=1
                sessions=[r for p in prior for r in days[p]["samples"]]
                if sessions and all(r["power"] for r in sessions):power_pairs+=1
                if sessions and all(r["pulse"] for r in sessions):pulse_pairs+=1
            result[str(lag)]={"recorded_duration_candidates":observed,"observed_power_candidates":power_pairs,
                              "observed_hr_candidates":pulse_pairs,"verified_pairs":0,"correlation":None}
        candidates_out[stream]=result
    a=audit(as_of,{"days":days,"counts":dict(counts)},wellness)
    return {"version":VERSION,"coverage":{k:v["usable_days"] for k,v in a["channels"].items()},
            "activity_counts":dict(counts),"recorded_days":a["days_with_recorded_cycling"],"recorded_hours":a["observed_cycling_hours"],
            "timing_audit":{"grid_statuses":dict(grid),"grid_issue_counts":dict(issues),"lap_statuses":dict(laps),"quality_counts":dict(quality),"review_reason_counts":dict(review_reasons),"days_excluded":90-len(usable)},
            "metadata_audit":{"field_statuses":{k:dict(v) for k,v in config.items()},"ftp_reference_match":dict(ftp_match),
                              "sensor_candidate_statuses":{k:dict(v) for k,v in sensor.items()},"metadata_failures":metadata_fail},
            "reference_scenario":{"ftp_w":ftp,"hrmax_bpm":hrmax,"qualified_sessions":sample_sessions,"candidate_core_seconds":core,
                                  "power_samples":sum(power.values()),"hr_samples":sum(pulse.values()),"power_zone_samples":dict(power),"hr_band_samples":dict(pulse),
                                  "observed_power_sample_sum_kj_not_total_work":round(watts/1000,3),
                                  "historical_calibration_confirmed":False,"sensor_attribution_confirmed":False,
                                  "not_training_load_or_physiological_thresholds":True,"no_interpolation":True},
            "recovery_baseline":baseline(wellness,ds,include_recovery_summary),
            "association_candidates":candidates_out,"verified_calendar_days":0,
            "physiological_validation":False,"automatic_training_decision":False,"learning_update":False,
            "private_rows_exported":False}

def run_live(client,uid,client_uid,as_of,zone,ftp,hrmax,*,consented=False,include_recovery_summary=False):
    if owner(uid)!=owner(client_uid) or consented is not True:raise InputError("owner and consent required")
    wellness=collect_wellness(client,uid,client_uid,as_of,consented=True)
    raws,enum=collect_activity_files(client,uid,client_uid,as_of,consented=True)
    result=run(raws,wellness,as_of,zone,ftp,hrmax,include_recovery_summary=include_recovery_summary,uid=uid)
    result["activity_enumeration"]=enum
    return result
