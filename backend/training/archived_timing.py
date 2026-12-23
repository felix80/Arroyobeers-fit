"""Recompute temporal evidence from private encrypted FIT series, never repair."""
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from cycling_observed.observed import candidates, lap_check
from cycling_calibration_audit.audit import discrepancy_bucket
from garmin_ingest.timing import reconcile
from .activity_series import read_series
from .models import ActivitySeries

CHANNELS = ("power_w", "hr_bpm", "cadence_rpm")
QUALIFIED = ("exact", "reconciled_integer_grid")


def inspect_timing(series):
    grid = reconcile(series)
    laps = lap_check(series)
    windows, topology, paired, _ = candidates(series)
    records = series["records"]
    ts = [r["timestamp_utc_s"] for r in records]
    if any(type(t) is not int for t in ts) or any(b <= a for a, b in zip(ts, ts[1:])):
        raise ValueError("invalid timestamps")
    qualified = grid["status"] in QUALIFIED and laps["status"] != "summary_disagreement" and topology == "paired"
    quality = ("qualified_observed_windows" if qualified and windows else
               "local_candidates_review_only" if windows else "no_safe_candidates")
    seconds = sum(b-a for a, b in windows)
    if seconds > 604800:
        raise ValueError("window limit")
    observed = Counter()
    longest_gap = 0
    gap_runs = 0
    for a, b in windows:
        left, right = bisect_left(ts, a), bisect_left(ts, b)
        last = a - 1
        for row in records[left:right]:
            t = row["timestamp_utc_s"]
            gap = t-last-1
            if gap:
                gap_runs += 1
                longest_gap = max(longest_gap, gap)
            last = t
            observed["record"] += 1
            for field in CHANNELS:
                value = row.get(field)
                if value is not None and not (field == "hr_bpm" and value <= 0):
                    observed[field] += 1
        gap = b-last-1
        if gap:
            gap_runs += 1
            longest_gap = max(longest_gap, gap)
    if any(n > seconds for n in observed.values()):
        raise ValueError("invalid coverage")
    last_event = series["timer_events"][-1]["timestamp_utc_s"] if series["timer_events"] else None
    start = series["start_utc_s"]
    end = start+series["elapsed_seconds"]
    zone = ZoneInfo(series["timezone"])
    first_day = datetime.fromtimestamp(start, timezone.utc).astimezone(zone).date()
    last_day = datetime.fromtimestamp(end-.001, timezone.utc).astimezone(zone).date()
    return {
        "grid_status": grid["status"], "cached_grid_agrees": grid == series["timer_grid"],
        "issues": grid["issues"], "lap_status": laps["status"],
        "topology": topology, "quality": quality,
        "paired_timer_vs_summary": discrepancy_bucket(None if paired is None else paired-series["timer_seconds"]),
        "last_event_vs_session_end": discrepancy_bucket(None if last_event is None else last_event-end),
        "core_seconds": seconds, "windows": len(windows), "observed": dict(observed),
        "missing": {f: seconds-observed[f] for f in ("record", *CHANNELS)},
        "longest_record_gap_seconds": longest_gap, "record_gap_runs": gap_runs,
        "cross_local_date": first_day != last_day,
        "local_date_agrees": first_day.isoformat() == series["local_date"],
        "start": start, "end": end,
    }


def audit(user, key):
    rows = ActivitySeries.objects.filter(activity__user=user).order_by("activity_id")
    report = {"archived": rows.count(), "verified": 0, "failed": 0,
              "no_repair_applied": True, "missing_samples_imputed": False,
              "whole_session_metrics_computed": False, "training_decision": False,
              "private_samples_exported": False}
    statuses, qualities, issues, laps, topology = (Counter() for _ in range(5))
    review_issues, review_laps, review_topology = (Counter() for _ in range(3))
    review_delta, review_end = Counter(), Counter()
    coverage = {k: {"activities": 0, "windows": 0, "core_seconds": 0,
                    "observed_samples": Counter(), "missing_samples": Counter(),
                    "record_gap_runs": 0, "longest_record_gap_seconds": 0}
                for k in ("qualified_observed_windows", "local_candidates_review_only", "no_safe_candidates")}
    envelopes = []
    flags = Counter()
    for pk in rows.values_list("activity_id", flat=True).iterator():
        try:
            result = inspect_timing(read_series(user.pk, pk, key)["series"])
        except Exception:
            report["failed"] += 1
            continue
        report["verified"] += 1
        statuses[result["grid_status"]] += 1
        issues.update(result["issues"])
        laps[result["lap_status"]] += 1
        topology[result["topology"]] += 1
        q = result["quality"]
        # Cached disagreement or date mismatch cannot enter qualified evidence.
        if not result["cached_grid_agrees"] or not result["local_date_agrees"]:
            q = "local_candidates_review_only" if result["windows"] else "no_safe_candidates"
        qualities[q] += 1
        if q != "qualified_observed_windows":
            review_issues.update(result["issues"])
            review_laps[result["lap_status"]] += 1
            review_topology[result["topology"]] += 1
            review_delta[result["paired_timer_vs_summary"]] += 1
            review_end[result["last_event_vs_session_end"]] += 1
        c = coverage[q]
        c["activities"] += 1
        for field in ("windows", "core_seconds", "record_gap_runs"):
            c[field] += result[field]
        c["observed_samples"].update(result["observed"])
        c["missing_samples"].update(result["missing"])
        c["longest_record_gap_seconds"] = max(c["longest_record_gap_seconds"], result["longest_record_gap_seconds"])
        flags["cached_grid_disagreement"] += not result["cached_grid_agrees"]
        flags["local_date_disagreement"] += not result["local_date_agrees"]
        flags["cross_local_date"] += result["cross_local_date"]
        envelopes.append((result["start"], result["end"]))
    starts = Counter(a for a, _ in envelopes)
    flags["same_start_conflict_groups"] = sum(n > 1 for n in starts.values())
    flags["same_start_conflict_activities"] = sum(n for n in starts.values() if n > 1)
    latest = None
    for a, b in sorted(envelopes):
        if latest is not None and a < latest:
            flags["overlap_with_prior_envelope"] += 1
        latest = b if latest is None else max(b, latest)
    report.update(grid_statuses=dict(statuses), quality_counts=dict(qualities),
                  issue_counts=dict(issues), lap_statuses=dict(laps), topology=dict(topology),
                  review={"issue_counts": dict(review_issues), "lap_statuses": dict(review_laps),
                          "topology": dict(review_topology), "paired_timer_vs_summary": dict(review_delta),
                          "last_event_vs_session_end": dict(review_end)},
                  coverage_by_quality=coverage, calendar_flags=dict(flags))
    return report
