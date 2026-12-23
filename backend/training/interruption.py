"""Private user-declared planning mode; no clinical reason, clearance or auto mutation."""
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError, OperationalError
from cycling_engine import InputError
from .models import Activity, TrainingInterruption

PAUSE_NOTICE="Pausa declarada. Revisa las sesiones existentes en Calendario; no se modifican automáticamente."
RETURN_NOTICE="Vuelta supervisada: únicamente borradores suaves dentro de los límites que has declarado. No equivale al alta médica."


def state(user,today):
    row=TrainingInterruption.objects.filter(user=user,reviewed_on__isnull=True).first()
    if row is None:
        row=TrainingInterruption.objects.filter(user=user).order_by("-pk").first()
        return {"status":"normal","revision":f"{row.pk}:{row.revision}" if row else "none"}
    out={"status":"paused" if row.return_on is None else "return_review",
         "revision":f"{row.pk}:{row.revision}","began_on":row.began_on.isoformat(),
         "return_on":row.return_on.isoformat() if row.return_on else None,
         "weekly_cap_minutes":row.weekly_cap_minutes,"session_cap_minutes":row.session_cap_minutes,
         "medical_clearance":False}
    # Records after the server date (clock correction) fail closed.
    if row.began_on>today or (row.return_on is not None and row.return_on>today):
        out["status"]="paused";out["date_review_required"]=True
    if row.return_on is not None and row.return_on<today:
        out["recorded_return_activity"]=Activity.objects.filter(user=user,date__gte=row.return_on,date__lt=today,minutes__gt=0).exclude(source="demo").exists()
    else:
        out["recorded_return_activity"]=False
    return out


def _caps(body):
    week,session=body.get("weekly_cap_minutes"),body.get("session_cap_minutes")
    if type(week) is not int or type(session) is not int or not 1<=session<=min(1440,week) or not 1<=week<=2400:
        raise InputError("Invalid return limits")
    return week,session


def change(user,today,body):
    """Only explicit transitions. An old UI cannot modify a newer state."""
    action=body.get("action")
    if action=="interruption_status":
        if set(body)!={"action"}:raise InputError("Invalid request")
        return report(user,today)
    expected={"action","revision","confirm"}
    if action=="start_return":expected|={"weekly_cap_minutes","session_cap_minutes","conditions_reviewed"}
    elif action=="finish_return":expected|={"response_reviewed","conditions_reviewed"}
    elif action!="pause_training":raise InputError("Invalid action")
    if set(body)!=expected or body["confirm"] is not True:
        raise InputError("Explicit confirmation required")
    if action in ("start_return","finish_return") and body["conditions_reviewed"] is not True:
        raise InputError("Conditions not reviewed")
    try:
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=user.pk)
            live=state(user,today)
            if live["revision"]!=body["revision"]:
                raise InputError("Changed planning state")
            row=TrainingInterruption.objects.filter(user=user,reviewed_on__isnull=True).first()
            if action=="pause_training":
                if row is None:
                    TrainingInterruption.objects.create(user=user,began_on=today)
                elif live["status"]=="return_review":
                    row.return_on=None;row.weekly_cap_minutes=None;row.session_cap_minutes=None
                    row.revision+=1;row.save(update_fields=["return_on","weekly_cap_minutes","session_cap_minutes","revision"])
            elif action=="start_return":
                if row is None or live["status"]!="paused" or live.get("date_review_required"):
                    raise InputError("No current pause")
                row.weekly_cap_minutes,row.session_cap_minutes=_caps(body)
                row.return_on=today;row.revision+=1
                row.save(update_fields=["return_on","weekly_cap_minutes","session_cap_minutes","revision"])
            else:
                if (row is None or live["status"]!="return_review" or body["response_reviewed"] is not True
                        or not live["recorded_return_activity"]):
                    raise InputError("Return response still needs review")
                row.reviewed_on=today;row.revision+=1;row.save(update_fields=["reviewed_on","revision"])
    except (IntegrityError,OperationalError):
        raise InputError("Concurrent planning change; repeat review") from None
    return report(user,today)


def report(user,today):
    value=state(user,today)
    return {"mode":"training_interruption","status":value["status"],"interruption":value,
            "notice":PAUSE_NOTICE if value["status"]=="paused" else RETURN_NOTICE if value["status"]=="return_review" else "Sin pausa de planificación activa.",
            "automatic_save":False,"automatic_decision":False,"medical_clearance":False,
            "existing_calendar_changed":False}


def weekly_guard(user,today,review,rows,existing,*,current=None):
    """Rows already verified by the weekly planner; no new prescription here."""
    live=current if current is not None else state(user,today)
    if live["status"]=="paused":return PAUSE_NOTICE
    if live["status"]!="return_review":return None
    config=review.get("structure")
    if config is not None and (not isinstance(config,dict) or config.get("kind") not in ("easy","deload")):
        return "Vuelta supervisada: los intervalos intensos quedan bloqueados."
    if review.get("decision")=="consider_progression" or (review.get("event_review") or {}).get("race_minutes"):
        return "Vuelta supervisada: no se propone progresión ni competición."
    if existing:
        return "Vuelta supervisada: comprueba las sesiones existentes en el calendario; vacía la semana propuesta si deseas un borrador de vuelta."
    if any(r["title"] not in ("Resistencia aeróbica suave","Recuperación suave") for r in rows):
        return "Vuelta supervisada: solo sesiones suaves."
    if sum(r["minutes"] for r in rows)>live["weekly_cap_minutes"] or any(r["minutes"]>live["session_cap_minutes"] for r in rows):
        return "El borrador supera los límites de vuelta declarados. Reduce disponibilidad o revisa el volumen; no se guardará."
    return None
