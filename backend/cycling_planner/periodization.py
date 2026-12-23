"""Conservative planning arithmetic. These are engineering limits, not dose-response models."""
from datetime import timedelta
from math import floor, fsum

REVIEW_FOCUS = ("competition_review", "post_event_review", "taper_review")
MINUTES_AFTER_LONG = 45
LONG_MINUTES = 90


def observed_closed_weeks(today, observations):
    """Two Monday–Sunday periods; observed only, not verified rest or load."""
    monday = today - timedelta(days=today.weekday())
    result = []
    for offset in (2, 1):
        left = monday - timedelta(weeks=offset)
        rows = [r for r in observations if str(left) <= r["date"] < str(left + timedelta(days=7))]
        result.append({"minutes": floor(fsum(r["duration_s"] for r in rows) / 60),
                       "activity_days": len({r["date"] for r in rows}),
                       "longest_minutes": floor(max((r["duration_s"] for r in rows), default=0) / 60)})
    return result


def event_cap_hint(today, observations, availability, context):
    """Optional starting point for explicit review, never a prescribed taper."""
    weeks = observed_closed_weeks(today, observations)
    reference = min(w["minutes"] for w in weeks)
    limit = availability.get("weekly_minutes")
    if not limit or reference < 20:
        return None
    reference = min(reference, limit)
    # A full race consumes an unknown fraction of the week until entered.
    if context["races"]:
        return {"observed_reference_minutes": reference, "suggested_total_cap_minutes": None}
    fraction = .60 if context["focus"] == "post_event_review" else .75
    suggested = floor(reference * fraction)
    return {"observed_reference_minutes": reference,
            "suggested_total_cap_minutes": suggested if suggested >= 20 else None}


def progression_cap(prior, actual, base, adherence, recovery, planning, today):
    """Explicit soft volume increase over prior plan, never over observed duration.

    The 10% ceiling is a product guard, not a physiological rule. The native
    planner still enforces the lower of two verified weeks and availability.
    """
    if (type(prior) is not int or prior < 20 or actual is None or actual <= prior
            or base["status"] != "draft_for_human_review"
            or base["season"]["weeks"][0]["focus"] in REVIEW_FOCUS
            or len([w for w in base.get("closed_calendar_weeks", []) if w["verified"]]) != 2
            or planning.get("existing_sessions")
            or adherence["unplanned_or_unlinked_activities"]
            or adherence["outcome_counts"]["completed"] != adherence["planned_sessions"]
            or any(r["rescheduled"] or r["linked_observed_seconds"] is None
                   or r["linked_observed_seconds"] < r["planned_minutes"]*60
                   for r in adherence["session_outcomes"])
            or recovery["symptoms"] != "none"
            or len(recovery["wellbeing"]) != 4 or min(recovery["wellbeing"].values()) < 4):
        return None
    monday = today - timedelta(days=today.weekday())
    if any(str(monday - timedelta(days=7)) <= e["date"] <= str(monday + timedelta(days=20))
           for e in planning.get("events", [])):
        return None
    cap = min(actual, base["budget"]["cap_minutes"], prior + max(1, prior // 10))
    return cap if cap > prior else None


def distribution(rows, budget):
    """Time assigned to planned roles, not time in physiological zones."""
    total = sum(r["minutes"] * 60 for r in rows)
    intervals = sum(s["seconds"] for r in rows for s in r["steps"] if s["intensity"] == "interval")
    recovery = sum(s["seconds"] for r in rows for s in r["steps"] if s["intensity"] in ("recovery","rest"))
    unclassified = (budget.get("existing_minutes", 0) + budget.get("race_minutes", 0)) * 60
    return {"draft_seconds": total, "interval_seconds": intervals, "recovery_seconds": recovery,
            "other_draft_seconds": total - intervals - recovery,
            "unclassified_committed_seconds": unclassified,
            "committed_seconds": total + unclassified,
            "unused_minutes": max(0, budget["cap_minutes"] - (total + unclassified) // 60),
            "physiological_zone_distribution": False, "actual_intensity_assessed": False}
