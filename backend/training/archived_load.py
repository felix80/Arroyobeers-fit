"""Descriptive load evidence from archived FIT, not a calendar or fitness model."""
from collections import Counter
from datetime import date, timedelta
from cycling_calibration_audit.audit import resolve
from cycling_field_validation.field import reference_samples
from .archived_timing import inspect_timing
from .activity_series import read_series
from .models import Activity, ActivitySeries


def activity_evidence(body, day, ftp, hrmax):
    series = body["series"]
    t = inspect_timing(series)
    row = {"day": day, "start": t["start"], "end": t["end"],
           "timer": series["timer_seconds"], "quality": t["quality"],
           "eligible": (t["quality"] == "qualified_observed_windows"
                        and t["cached_grid_agrees"] and t["local_date_agrees"]
                        and not t["cross_local_date"] and series["local_date"] == day.isoformat())}
    if not row["eligible"]:
        return row
    fixed = reference_samples(series, ftp, hrmax)
    row.update(fixed=fixed, recorded_power=None, recorded_pulse=None)
    config = body["metadata"]["recorded_config"]
    recorded_ftp, _ = resolve(config, ("configured_ftp_w", "session_threshold_power_w"))
    recorded_hr, _ = resolve(config, ("configured_hrmax_bpm", "profile_biking_hrmax_bpm"))
    if recorded_ftp is not None and fixed["power"]:
        row["recorded_power"] = reference_samples(series, recorded_ftp, hrmax)["power"]
    if recorded_hr is not None and fixed["pulse"]:
        row["recorded_pulse"] = reference_samples(series, ftp, recorded_hr)["pulse"]
    return row


def exclude_overlaps(rows):
    """Mark every member of connected overlapping session envelopes."""
    active = []
    for row in sorted(rows, key=lambda x: (x["start"], x["end"])):
        active = [r for r in active if r["end"] > row["start"]]
        if active:
            row["overlap"] = True
            for other in active:
                other["overlap"] = True
        active.append(row)


def summarize(rows, db_days, start, end):
    selected = [r for r in rows if start <= r["day"] <= end]
    db = [d for d in db_days if start <= d <= end]
    result = {"db_activity_rows": len(db), "archived_readable_activities": len(selected),
              "days_with_db_activity": len(set(db)),
              "days_without_db_activity_not_verified_rest": (end-start).days+1-len(set(db)),
              "reported_timer_seconds_sum_not_verified": round(sum(r["timer"] for r in selected), 3),
              "qualified_nonoverlapping_activities": 0, "excluded_overlap_activities": 0,
              "excluded_timing_or_date_activities": 0, "qualified_core_seconds": 0,
              "observed_power_samples": 0, "observed_hr_samples": 0, "observed_power_sum_kj_not_total_work": None,
              "fixed_power_reference_counts": Counter(), "fixed_hr_reference_counts": Counter(),
              "matched_power_fixed_counts": Counter(), "matched_power_recorded_counts": Counter(),
              "matched_hr_fixed_counts": Counter(), "matched_hr_recorded_counts": Counter(),
              "matched_power_activities": 0, "matched_hr_activities": 0,
              "verified_calendar_days": 0}
    watts = 0.
    for r in selected:
        if r.get("overlap"):
            result["excluded_overlap_activities"] += 1
            continue
        if not r["eligible"]:
            result["excluded_timing_or_date_activities"] += 1
            continue
        result["qualified_nonoverlapping_activities"] += 1
        f = r["fixed"]
        result["qualified_core_seconds"] += f["core_seconds"]
        result["observed_power_samples"] += sum(f["power"].values())
        result["observed_hr_samples"] += sum(f["pulse"].values())
        watts += f["observed_watt_seconds"]
        result["fixed_power_reference_counts"].update(f["power"])
        result["fixed_hr_reference_counts"].update(f["pulse"])
        for kind, field in (("power", "power"), ("hr", "pulse")):
            recorded = r["recorded_"+field]
            if recorded is not None:
                result["matched_"+kind+"_activities"] += 1
                result["matched_"+kind+"_fixed_counts"].update(f[field])
                result["matched_"+kind+"_recorded_counts"].update(recorded)
    if result["observed_power_samples"]:
        result["observed_power_sum_kj_not_total_work"] = round(watts/1000, 3)
    return result


def audit_load(user, key, as_of, ftp, hrmax):
    """Use only readable archived series; current day is deliberately excluded."""
    end = as_of-timedelta(days=1)
    rows = []
    failed = 0
    db_days = list(Activity.objects.filter(user=user, date__lte=end).values_list("date", flat=True))
    archive = ActivitySeries.objects.filter(activity__user=user, activity__date__lte=end)
    for pk, day in archive.values_list("activity_id", "activity__date").iterator():
        try:
            rows.append(activity_evidence(read_series(user.pk, pk, key), day, ftp, hrmax))
        except Exception:
            failed += 1
    exclude_overlaps(rows)
    starts = {"last_7_closed_days": as_of-timedelta(days=7),
              "last_30_closed_days": as_of-timedelta(days=30),
              "last_90_closed_days": as_of-timedelta(days=90)}
    if db_days:
        starts["all_recorded_closed_dates"] = min(db_days)
    return {"archived_closed": archive.count(), "readable_closed": len(rows), "failed": failed,
            "reference_scenario": {"ftp_w": ftp, "hrmax_bpm": hrmax,
                                   "not_historical_calibration": True, "not_lactate_thresholds": True},
            "windows": {label: summarize(rows, db_days, start, end) for label, start in starts.items()},
            "sources_attributed": False, "calendar_confirmed": False, "missing_samples_imputed": False,
            "whole_session_np_tss_trimp": None, "ctl_atl_tsb": None,
            "physiological_validation": False, "automatic_decision": False,
            "private_activity_rows_exported": False}
