"""Owner-facing opt-in and prospective capture; predictions remain experimental."""
from datetime import timedelta
import sqlite3
from django.conf import settings
from django.db import DatabaseError
from cycling_engine import InputError
from cycling_prospective import PredictionLedger
from .learning_consent import authorized_archive,grant,revoke,record_load
from .models import ScientificLearningConsent,Activity

CONTEXT="owner-reviewed-cycling-duration-v1"


def status(user,today):
    present=ScientificLearningConsent.objects.filter(user=user).exists()
    out={"mode":"individual_learning_review","status":"disabled" if not settings.SCIENTIFIC_LEARNING_ENABLED else "consent_required",
         "consent_row_present":present,"review_date":str(today-timedelta(days=1)),
         "reviewed_load_days":0,"reviewed_outcome_days":0,"pilot_statuses":[],"automatic_training_decision":False,
         "automatic_progression":False,"physiological_validation":False,"automatic_capture":False}
    if not present or not settings.SCIENTIFIC_LEARNING_ENABLED:return out
    try:
        with authorized_archive(user) as (u,a):
            rows,_=a.scan()
            latest={(r["kind"],r["metric"],r["date"]):r for _,r in rows}
            pilot=PredictionLedger(a).pilot_report(u.pk,consented=True)
            out.update(status="authorized_research_only",
                reviewed_load_days=sum(r["kind"]=="load" and r["metric"]=="duration_minutes" and r["reviewed"] and r["status"]!="unknown" for r in latest.values()),
                reviewed_outcome_days=len({r["date"] for r in latest.values() if r["kind"]=="outcome" and r["reviewed"] and r["status"]=="observed"}),
                pilot_statuses=[{"status":p["status"],"matched_days":p["matched_days"],
                    "closed_target_days":p["closed_target_days"],"planned_days":p["planned_days"],
                    "error_drift":p["error_drift"]["status"],"interval_scored":p["intervals"]["scored"],
                    "criteria":p["criteria"]} for p in pilot["pilots"]])
    except (InputError,OSError,ValueError,DatabaseError,sqlite3.Error):
        out["status"]="authorization_or_archive_review_required"
    return out


def change(user,today,body):
    action=body["action"]
    if action=="learning_status" and set(body)=={"action"}:
        return status(user,today)
    if action=="grant_learning" and set(body)=={"action","confirm"} and body["confirm"] is True:
        grant(user,explicit_consent=True)
    elif action=="revoke_learning" and set(body)=={"action","confirm"} and body["confirm"] is True:
        revoke(user,explicit_confirmation=True)
    elif action=="record_learning_duration":
        if set(body)!={"action","date","minutes","confirm"} or body["confirm"] is not True:
            raise InputError("Explicit closed-day review required")
        day=today-timedelta(days=1)
        if body["date"]!=str(day) or type(body["minutes"]) is not int or not 0<=body["minutes"]<=1440:
            raise InputError("Invalid closed-day duration")
        # A claimed rest day contradicts an existing activity. Never infer rest
        # from a missing row, nor automatically fill old dates.
        if body["minutes"]==0 and Activity.objects.filter(user=user,date=day).exclude(source="demo").exists():
            raise InputError("Rest conflicts with recorded activity")
        record_load(user,day,status="rest" if body["minutes"]==0 else "complete",
                    value=body["minutes"],context=CONTEXT,calendar_reviewed=True)
    else:
        raise InputError("Invalid learning operation")
    return status(user,today)
