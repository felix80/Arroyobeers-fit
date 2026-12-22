"""Private prospective calendar reference and native adaptive review.

No retroactive reference, automatic workout creation, or unverified load metrics.
"""
from datetime import timedelta
from django.core import signing
from django.db import IntegrityError,transaction
from django.utils.crypto import constant_time_compare
from cycling_engine import InputError
from cycling_adaptive import replan_native
from cycling_adaptive.adaptive import closed_week,digest
from .structured import options, weekly_context
from .weekly_review import draft_basis
from .local_coach import (VERSION,StaleDraftReview,planning_inputs,review_checklist,
                          apply_review,_review_fingerprint,BLOCKER_LABELS)
from .models import ScientificPlanBaseline

ARCHIVE_SALT="cycling-prospective-baseline-v1"
ADAPT_SALT="cycling-adaptation-v1"
FLAGS=("calendar_reviewed","efforts_reviewed","load_reviewed","symptoms_none")
ADAPT_FLAGS=("missed_reviewed","unplanned_reviewed","other_load_reviewed","calendar_changes_reviewed")
ADAPT_LABELS={
    "previous_plan_not_confirmed":"Falta una referencia prospectiva confirmada.",
    "review_week_not_verified":"Falta confirmar cada día de la semana revisada.",
    "no_previous_sessions_use_initial_planner":"No hay sesiones en la referencia anterior.",
    "unresolved_session_outcomes":"Falta revisar el resultado de alguna sesión.",
    "missed_or_partial_sessions_require_review":"Revisa las sesiones omitidas o parciales.",
    "unlinked_activities_require_review":"Revisa las actividades sin vínculo.",
    "other_load_requires_review":"Falta revisar otras cargas.",
    "calendar_changes_require_review":"Falta revisar cambios del calendario.",
    "decision_not_confirmed":"Falta elegir una decisión de revisión.",
    "automatic_progression_disabled":"La progresión automática está desactivada.",
    "reviewed_progression_not_supported":"El aumento revisado requiere dos semanas verificadas, todas las sesiones realizadas, ninguna actividad sin enlace, buen estado actual y un límite que no exceda el volumen ya realizado.",
    "insufficient_verified_volume":"Duración verificada insuficiente.",
    "explicit_lower_reviewed_cap_required":"Para reducir, indica un límite menor que el techo de revisión.",
    "reviewed_cap_exceeds_nonprogression_ceiling":"El límite supera el techo sin progresión.",
}


def _token(payload,salt):
    return signing.dumps(payload,salt=salt)


def _read_ticket(ticket,salt,user,today):
    if not isinstance(ticket,str) or len(ticket)>2048:raise InputError("Ticket inválido")
    try:
        row=signing.loads(ticket,salt=salt,max_age=900)
    except signing.BadSignature:
        raise StaleDraftReview("Revisión caducada o inválida") from None
    if not isinstance(row,dict) or row.get("uid")!=user.pk or row.get("date")!=today.isoformat():
        raise StaleDraftReview("Revisión inválida")
    return row


def _next_week(today):
    return today-timedelta(days=today.weekday())+timedelta(days=7)


def _baseline_contents(planning,existing):
    if not 1<=len(existing)<=100:raise InputError("Se necesita entre una y cien sesiones previstas")
    if any(r["completed"] or r["actual_minutes"] is not None or not 1<=r["minutes"]<=1440 for r in existing):
        raise InputError("Sesiones futuras inválidas")
    return {"sessions":[{"id":str(r["id"]),"date":r["date"].isoformat(),"minutes":r["minutes"],"title":r["title"]}
                        for r in sorted(existing,key=lambda r:(r["date"],r["id"]))],
            "weekly_availability_minutes":planning["availability"]["weekly_minutes"]}


def _archive_digest(user_id,week,captured_on,content):
    return digest({"user_id":user_id,"week_start":week.isoformat(),"captured_on":captured_on.isoformat(),"content":content})


def can_replan(row,existing):
    # A moved workout must not silently become a duplicate in its original week.
    if existing or not constant_time_compare(row.content_digest,
            _archive_digest(row.user_id,row.week_start,row.captured_on,row.content)):
        return False
    from .models import Workout
    ids=[int(r["id"]) for r in row.content["sessions"]]
    return bool(ids) and not Workout.objects.filter(user_id=row.user_id,pk__in=ids).exists()


def archived_notice(row,existing):
    period=f"{row.week_start} – {row.week_start+timedelta(days=6)}"
    if existing:
        days=", ".join(sorted({str(r["date"]) for r in existing}))
        return f"Semana {period}. Hay {len(existing)} sesiones en Calendario ({days}). Ya hay una referencia guardada para esa semana."
    if can_replan(row,existing):
        return f"Semana {period} sin sesiones. Se conserva la referencia anterior. Puedes preparar y aceptar un nuevo borrador semanal."
    return f"Semana {period} sin sesiones. Revisa si se trasladaron entrenamientos a otra semana o si hay un problema con la referencia."


def prepare_baseline(user,today):
    snapshot,planning,context,report,existing=planning_inputs(user,today)
    week=_next_week(today)
    row=ScientificPlanBaseline.objects.filter(superseded_at__isnull=True,user=user,week_start=week).first()
    if row:
        return {"mode":"baseline_archive","status":"already_archived","week_start":week.isoformat(),
                "calendar_dates":sorted({str(r["date"]) for r in existing}),"notice":archived_notice(row,existing)}
    if not existing:
        return {"mode":"baseline_archive","status":"blocked","week_start":week.isoformat(),
                "notice":"Prepara un borrador semanal antes de conservar una referencia."}
    content=_baseline_contents(planning,existing)
    ticket=_token({"uid":user.pk,"date":today.isoformat(),"fingerprint":_review_fingerprint(snapshot,planning,context,existing)},ARCHIVE_SALT)
    return {"mode":"baseline_archive","status":"review_required","week_start":week.isoformat(),
            **content,"ticket":ticket,"notice":"Se conservarán las fechas y duración previstas. No se modificarán tus entrenamientos."}


def confirm_baseline(user,today,body):
    if set(body)!={"action","ticket","confirm"} or body["confirm"] is not True:raise InputError("Confirmación no válida")
    ticket=_read_ticket(body["ticket"],ARCHIVE_SALT,user,today)
    snapshot,planning,context,report,existing=planning_inputs(user,today)
    if not constant_time_compare(ticket.get("fingerprint",""),_review_fingerprint(snapshot,planning,context,existing)):
        raise StaleDraftReview("Datos modificados")
    week=_next_week(today);content=_baseline_contents(planning,existing)
    try:
        with transaction.atomic():
            row=ScientificPlanBaseline.objects.create(user=user,week_start=week,captured_on=today,content=content,
                       content_digest=_archive_digest(user.pk,week,today,content))
    except IntegrityError:
        if ScientificPlanBaseline.objects.filter(superseded_at__isnull=True,user=user,week_start=week).exists():
            raise StaleDraftReview("Ya existe la referencia") from None
        raise
    return {"mode":"baseline_archive","status":"archived","week_start":week.isoformat(),
            "notice":"Referencia semanal conservada. Ningún entrenamiento del calendario ha cambiado."}


def _previous(user,today):
    start,_=closed_week(today)
    row=ScientificPlanBaseline.objects.filter(superseded_at__isnull=True,user=user,week_start=start).first()
    if row is None:return None
    if row.captured_on>=row.week_start or not constant_time_compare(row.content_digest,
                    _archive_digest(user.pk,row.week_start,row.captured_on,row.content)):
        raise InputError("Referencia anterior no válida")
    return row


def _previous_plan(row):
    return {"id":str(row.pk),"week_start":row.week_start.isoformat(),"confirmed":True,
            "sessions":[{k:s[k] for k in ("id","date","minutes")} for s in row.content["sessions"]],
            "weekly_availability_minutes":row.content["weekly_availability_minutes"]}


def _observed(snapshot,today):
    start,end=closed_week(today)
    return [{"id":str(r["id"]),"date":r["date"],"title":r["title"],"minutes":round(r["duration_seconds"]/60,1)
             if r["duration_seconds"] is not None else r["minutes"]}
            for r in snapshot["activities"] if start.isoformat()<=r["date"]<=end.isoformat() and r["source"]!="demo"]


def prepare_adaptation(user,today):
    from .interruption import state as interruption_state,PAUSE_NOTICE
    live=interruption_state(user,today)
    if live["status"]=="paused":
        return {"mode":"supervised_draft_preview","status":"blocked","reasons":[PAUSE_NOTICE],
                "sessions":[],"plan_creation_enabled":False,"automatic_save":False}

    previous=_previous(user,today)
    if previous is None:
        return {"mode":"adaptive_checklist","status":"blocked","reasons":["No hay una referencia de la última semana cerrada registrada antes de su comienzo. No se reconstruye retrospectivamente."],"sessions":[]}
    snapshot,planning,context,report,existing=planning_inputs(user,today)
    ticket=_token({"uid":user.pk,"date":today.isoformat(),"archive":previous.pk,"archive_digest":previous.content_digest,
                  "fingerprint":_review_fingerprint(snapshot,planning,context,existing),"interruption_revision":live["revision"]},ADAPT_SALT)
    result=review_checklist(planning,context,report,existing,today)
    choices=options(snapshot,today)
    choices["choices"]={k:v for k,v in choices["choices"].items() if k in ("easy","deload")}
    result.update(weekly_context=weekly_context(user,today),structure_options=choices,mode="adaptive_checklist",ticket=ticket,previous_week=previous.week_start.isoformat(),
                  previous_sessions=previous.content["sessions"],observed_activities=_observed(snapshot,today))
    return result


def preview_adaptation(user,today,body):
    keys={"action","ticket","confirmed_dates","session_outcomes","decision","reviewed_cap_minutes",*FLAGS,*ADAPT_FLAGS}
    if "structure" in body:keys.add("structure")
    if "event_review" in body:keys.add("event_review")
    if set(body)!=keys or body["action"]!="preview_adaptation":raise InputError("Solicitud inválida")
    ticket=_read_ticket(body["ticket"],ADAPT_SALT,user,today)
    previous=_previous(user,today)
    if previous is None or ticket.get("archive")!=previous.pk or ticket.get("archive_digest")!=previous.content_digest:
        raise StaleDraftReview("Referencia modificada")
    from .interruption import state as interruption_state
    if ticket.get("interruption_revision")!=interruption_state(user,today)["revision"]:
        raise StaleDraftReview("Ha cambiado la pausa o la vuelta al entrenamiento")
    snapshot,planning,context,report,existing=planning_inputs(user,today)
    if not constant_time_compare(ticket.get("fingerprint",""),_review_fingerprint(snapshot,planning,context,existing)):
        raise StaleDraftReview("Datos modificados")
    reviewed=apply_review(planning,context,report,today,body)
    if any(type(body[k]) is not bool for k in ADAPT_FLAGS):raise InputError("Confirmaciones inválidas")
    if body["decision"] not in ("maintain","reduce","unknown","consider_progression"):raise InputError("Decisión inválida")
    outcomes=body["session_outcomes"]
    if not isinstance(outcomes,list) or len(outcomes)>100:raise InputError("Resultados inválidos")
    if any(not isinstance(o,dict) or not isinstance(o.get("activity_ids"),list) or len(o["activity_ids"])>100 for o in outcomes):
        raise InputError("Enlaces inválidos")
    review={"date":today.isoformat(),"session_outcomes":outcomes,"action":body["decision"],
            "reviewed_cap_minutes":body["reviewed_cap_minutes"],**{k:body[k] for k in ADAPT_FLAGS}}
    if body["decision"]=="consider_progression":
        from .wellbeing import history_declines
        if interruption_state(user,today)["status"]!="normal" or len(history_declines(user,today))>=2:
            return {"status":"review_required","mode":"adaptive_preview","sessions":[],"can_accept":False,
                    "reasons":["La pausa, vuelta o evolución de las sensaciones exige revisar antes de progresar."],
                    "automatic_save":False,"automatic_progression":False,"prescription_enabled":False}
    native=replan_native(snapshot,user.pk,planning,reviewed,context,_previous_plan(previous),review)
    observed=native["adherence"]
    reasons=[ADAPT_LABELS.get(b,BLOCKER_LABELS.get(b.split(":")[-1],"Revisión adicional requerida.")) for b in native["blockers"]]
    result={"mode":"adaptive_preview","status":native["status"],"engine":VERSION,
            "blockers":native["blockers"],"reasons":reasons+[r["message"] for r in native["reasons"]],
            "adherence":{k:observed[k] for k in ("planned_minutes","observed_minutes","observed_activities","outcome_counts",
                       "calendar_complete","unplanned_or_unlinked_activities","linked_observed_minutes","session_outcomes")},
            "calendar_source":"athlete_self_attestation","next_week_start":native["next_week_start"],"next_week_end":native["next_week_end"],
            "nonprogression_ceiling_minutes":native["nonprogression_ceiling_minutes"],
            "reviewed_progression_ceiling_minutes":native["reviewed_progression_ceiling_minutes"],"automatic_save":False,
            "prescription_enabled":False,"automatic_progression":False,"sessions":[],"plan":{"sessions":[]},
            "notice":"Comparación de duración y resultados declarados, no de intensidad ni diagnóstico. Borrador sin guardado."}
    if native["status"]=="draft_for_human_review":
        if native["target"]["mode"]!="rpe_open" or any(st["target"]!="open" or st["low"] is not None or st["high"] is not None
                    for row in native["draft"]["sessions"] for st in row["steps"]):raise InputError("Objetivo no autorizado")
        from .scientific_acceptance import offer_draft
        result["basis"]=draft_basis(snapshot,native)
        result["draft_minutes"]=native["draft_minutes"]
        offer_draft(user,today,body,result,native["draft"]["sessions"],existing)
    return result
