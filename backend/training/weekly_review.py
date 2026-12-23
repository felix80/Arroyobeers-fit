"""Review inputs for the next week. No calibration or access to wellness data."""
from datetime import timedelta

from cycling_engine import InputError
from cycling_planner.planner import events, outline


def event_context(planning, today):
    start = today + timedelta(days=7 - today.weekday())
    scheduled = events(planning["events"])
    week = outline(today, start, scheduled, 1)["weeks"][0]
    if week["focus"] not in ("competition_review", "post_event_review", "taper_review"):
        return None
    return {
        "focus": week["focus"],
        "week_start": week["week_start"],
        "week_end": week["week_end"],
        "races": [{"id": e["id"], "date": e["date"].isoformat(), "discipline": e["discipline"],
                   "priority": e["priority"]} for e in scheduled if e["id"] in week["event_ids"]],
    }


def apply_event_review(planning, today, body):
    # Old clients leave the original planner blockers intact.
    if "event_review" not in body:
        return
    context = event_context(planning, today)
    review = body["event_review"]
    if (context is None or not isinstance(review, dict)
            or set(review) != {"confirmed", "cap_minutes", "race_minutes"}
            or review["confirmed"] is not True):
        raise InputError("Revisión de competición no válida")
    cap = review["cap_minutes"]
    durations = review["race_minutes"]
    if (type(cap) is not int or not 1 <= cap <= 10080
            or not isinstance(durations, dict)
            or set(durations) != {race["id"] for race in context["races"]}
            or any(type(v) is not int or not 1 <= v <= 1440 for v in durations.values())):
        raise InputError("Duraciones o límite no válidos")
    planning.update(recovery_review=True, reviewed_weekly_cap_minutes=cap)
    for event in planning["events"]:
        if event["id"] in durations:
            event["estimated_minutes"] = durations[event["id"]]


def draft_basis(snapshot, native):
    # Latest entries are context only. Never substitute configured sensor
    # values or infer a physiological threshold from HRmax.
    ftp = max(snapshot["ftp_history"], key=lambda r: r["date"], default=None)
    hr = max(snapshot["hr_history"], key=lambda r: r["date"], default=None)
    return {
        "focus": native["season"]["weeks"][0]["focus"],
        "budget": native.get("final_budget", native.get("budget")),
        "target_mode": "rpe_open",
        "ftp_record": {"date": ftp["date"], "watts": ftp["watts"]} if ftp else None,
        "hr_record_date": hr["date"] if hr else None,
        "garmin_recovery_used": False,
        "individual_prediction_used": False,
        "automatic_progression": False,
    }
