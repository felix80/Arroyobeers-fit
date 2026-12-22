"""Read-only daily joint review. No candidate, clearance, or workout modification."""
from datetime import timedelta
from cycling_engine import InputError
from cycling_recovery.description import describe, joint_indicators
from .interruption import state as interruption_state
from .garmin_wellness import current_recovery_report
from .wellbeing import FIELDS, closed_history
from .models import Activity,Workout,Wellbeing

def daily_review(user,today,*,comparable_device_context_reviewed=False):
    if type(comparable_device_context_reviewed) is not bool:raise InputError("Invalid context")
    current=current_recovery_report(user,today)
    try:desc=describe(current,str(today),comparable_device_context_reviewed)
    except (InputError,KeyError,TypeError,ValueError):
        desc=describe(None,str(today),False)
    wellbeing=Wellbeing.objects.filter(user=user,date=today).values(*FIELDS).first() or dict.fromkeys(FIELDS)
    end=today-timedelta(days=1)
    subjective=closed_history(user,today)
    interruption=interruption_state(user,today)
    indicators=joint_indicators(desc,subjective,wellbeing)
    rows=list(Activity.objects.filter(user=user,date__range=(today-timedelta(days=28),end))
              .values("date","minutes","source")[:10001])
    load={}
    for days in (7,28):
        start=today-timedelta(days=days)
        selected=[r for r in rows if r["date"]>=start]
        # No missing date interpreted as a verified rest day. Manual/FIT/Garmin
        # records describe stored duration, not verified internal/external stress.
        valid=len(rows)<=10000 and all(0<r["minutes"]<=1440 and r["source"]!="demo" for r in selected)
        load[str(days)]={"start":str(start),"end":str(end),
                         "recorded_sessions":len(selected) if valid else None,
                         "recorded_minutes":sum(r["minutes"] for r in selected) if valid else None,
                         "recorded_days":len({r["date"] for r in selected}) if valid else None,
                         "calendar_complete":False}
    sessions=list(Workout.objects.filter(user=user,date=today).values("id","title","minutes","completed")[:1001])
    blockers=["calendar_not_verified","current_symptoms_not_reviewed","historical_calibration_not_verified",
              "daily_plan_reference_not_verified","joint_load_recovery_not_reviewed",
              "recovery_schema_not_verified","device_context_not_reviewed"]
    if comparable_device_context_reviewed and desc["status"]=="descriptive_only":
        blockers.remove("device_context_not_reviewed")
    if interruption["status"]!="normal":blockers.append("declared_"+interruption["status"])
    if desc["status"]=="no_current_snapshot":blockers.append("no_current_recovery_snapshot")
    if any(v is None for v in wellbeing.values()):blockers.append("subjective_context_incomplete")
    if len(sessions)>1000:
        sessions=[];blockers.append("calendar_limit_exceeded")
    return {"mode":"daily_joint_review","status":"review_required","as_of":str(today),
            "wellbeing_today":wellbeing,"load":load,"today_sessions":sessions,
            "subjective_history":subjective,"review_indicators":indicators,"interruption":interruption,
            "recovery":{"status":desc["status"],"coverage":desc["coverage"],"signals":desc["signals"],
                        "endpoint_status":desc.get("endpoint_status",{}),"metrics":desc.get("metrics",{}),
                        "context_owner_reviewed":desc.get("context_owner_reviewed",False)},
            "blockers":blockers,"candidate":None,"automatic_training_decision":False,
            "automatic_save":False,"prescription_enabled":False}
