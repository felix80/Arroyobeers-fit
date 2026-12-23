"""Descriptive power-duration candidate groups; no physiological test inference."""
from bisect import bisect_left
from collections import Counter
from datetime import timedelta
from cycling_analysis.analysis import observed_peaks, DURATIONS
from cycling_observed.observed import candidates
from .archived_timing import inspect_timing
from .archived_load import exclude_overlaps
from .device_audit import alias, DISCIPLINES
from .activity_series import read_series
from .models import ActivitySeries, DeviceCandidateIdentity


def unique_token(metadata, channel):
    entry = metadata["device_candidates"][channel]
    values = entry["candidates"]
    if entry["status"] != "single_candidate" or entry["unidentified_messages"] != 0 or len(values) != 1:
        return None
    alias(channel, values[0])
    return values[0]


def evidence(body, day):
    s = body["series"]
    t = inspect_timing(s)
    result = {"day": day, "start": t["start"], "end": t["end"],
              "eligible": (t["quality"] == "qualified_observed_windows" and t["cached_grid_agrees"]
                           and t["local_date_agrees"] and not t["cross_local_date"]
                           and s["local_date"] == day.isoformat())}
    if not result["eligible"]:
        return result
    meta = body["metadata"]
    disc = meta["discipline_candidate"]
    if disc not in DISCIPLINES:
        raise ValueError("invalid discipline")
    power_id = unique_token(meta, "power")
    hr_id = unique_token(meta, "hr")
    result.update(discipline=disc, power_id=power_id, hr_id=hr_id,
                  peaks={}, longest_power_run=0, longest_paired_run=0,
                  power_samples=t["observed"].get("power_w", 0),
                  hr_samples=t["observed"].get("hr_bpm", 0))
    if not power_id or not result["power_samples"]:
        return result
    intervals, _, _, _ = candidates(s)
    records = s["records"]
    ts = [r["timestamp_utc_s"] for r in records]
    for a,b in intervals:
        p = [None]*(b-a)
        h = [None]*(b-a)
        for r in records[bisect_left(ts,a):bisect_left(ts,b)]:
            idx = r["timestamp_utc_s"]-a
            p[idx] = r.get("power_w")
            if hr_id:
                h[idx] = r.get("hr_bpm")
        pr = paired = 0
        for w, bpm in zip(p,h):
            pr = pr+1 if w is not None else 0
            paired = paired+1 if w is not None and bpm is not None and bpm>0 else 0
            result["longest_power_run"] = max(result["longest_power_run"],pr)
            result["longest_paired_run"] = max(result["longest_paired_run"],paired)
        for duration, peak in observed_peaks(p).items():
            slot = result["peaks"].setdefault(duration, {"w":peak["w"],"windows":0})
            slot["w"] = max(slot["w"],peak["w"])
            slot["windows"] += peak["valid_windows"]
    return result


def summarize(rows, registrations, *, include_values=False):
    counts = Counter()
    groups = {}
    seen = {}
    for r in rows:
        counts["readable"] += 1
        if r.get("overlap") or not r["eligible"]:
            counts["excluded_temporal_or_overlap"] += 1
            continue
        counts["qualified"] += 1
        if not r["power_samples"]:
            counts["qualified_without_power"] += 1
            continue
        if not r["power_id"]:
            counts["qualified_power_without_unique_candidate"] += 1
            continue
        counts["qualified_power_with_unique_candidate"] += 1
        token = r["power_id"]
        handle = alias("power", token)
        if handle in seen and seen[handle]!=token:
            raise ValueError("alias collision")
        seen[handle]=token
        key = (handle,r["discipline"])
        g = groups.setdefault(key, {"candidate":handle,"discipline_candidate":r["discipline"],
            "candidate_identity_reviewed":token in registrations,"activities":0,"power_samples":0,
            "activities_with_paired_candidate_1200s":0,"activities_with_contiguous_power_3600s":0,
            "power_duration":{str(n):{"activities_with_windows":0,"valid_windows":0} for n in DURATIONS}})
        g["activities"] += 1
        g["power_samples"] += r["power_samples"]
        g["activities_with_paired_candidate_1200s"] += r["longest_paired_run"] >= 1200
        g["activities_with_contiguous_power_3600s"] += r["longest_power_run"] >= 3600
        for n, peak in r["peaks"].items():
            d = g["power_duration"][str(n)]
            d["activities_with_windows"] += 1
            d["valid_windows"] += peak["windows"]
            if include_values:
                d["best_observed_w"] = max(d.get("best_observed_w",0),round(peak["w"],2))
    return {"counts":dict(counts), "candidate_groups":[g for _,g in sorted(groups.items())]}


def audit_performance(user, key, as_of, *, include_values=False):
    rows = []
    failed = 0
    query = ActivitySeries.objects.filter(activity__user=user, activity__date__lt=as_of)
    for pk,day in query.values_list("activity_id","activity__date").iterator():
        try:
            rows.append(evidence(read_series(user.pk,pk,key),day))
        except Exception:
            failed += 1
    exclude_overlaps(rows)
    registrations = set(DeviceCandidateIdentity.objects.filter(user=user,channel="power").values_list("candidate",flat=True))
    return {"archived_closed":query.count(),"readable":len(rows),"failed":failed,
            "last_90_closed_days":summarize([r for r in rows if r["day"]>=as_of-timedelta(days=90)],registrations,include_values=include_values),
            "all_recorded_closed_dates":summarize(rows,registrations,include_values=include_values),
            "power_values_included":include_values,"not_maximal_effort_confirmation":True,
            "source_attribution_confirmed":False,"cross_sensor_comparison":False,
            "ftp_cp_lt1_lt2_estimated":False,"drift_or_durability_measured":False,
            "physiological_validation":False,"automatic_training_decision":False,
            "private_activity_rows_exported":False}
