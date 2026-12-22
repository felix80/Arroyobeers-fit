"""Single scientific coach: observations and supervised draft preview.

No legacy fallback, no plan persistence or prescription.
"""
from cycling_library.modalities import native_discipline
from datetime import timedelta
from cycling_engine import InputError
from garmin_bridge.django_source import report_from_models
from . import models
from .structured import recommend, weekly_context, restrict_options
from .weekly_review import apply_event_review, draft_basis, event_context

VERSION="0.38.0"
def profile_setup(profile):
    names=("Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo")
    limits=(profile.daily_limits or {}) if profile else {}
    rest=(profile.rest_days or []) if profile else []
    weekly=int(profile.weekly_hours*60) if profile else 0
    days=[{"day":name,"minutes":limits.get(str(i)),"rest":i in rest} for i,name in enumerate(names)]
    return {"ready":profile is not None,"missing":[] if profile else ["Configura tu perfil."],
            "weekly_minutes":weekly,"days":days,"engine":VERSION,"mode":"read_only_native_summary",
            "plan_creation_enabled":False}

def scientific_report(user,today):
    # The authenticated server user is the sole source of identity. No query
    # parameters, client-supplied snapshots or Garmin requests.
    result={"engine":VERSION,"status":"blocked","start":str(today-timedelta(days=90)),
            "end":str(today-timedelta(days=1)),"mode":"read_only_native_summary",
            "sessions":[],"plan":{"sessions":[]},"automatic_save":False,
            "prescription_enabled":False,"plan_creation_enabled":False,
            "historical_calibration_verified":False,"calendar_complete":False,
            "notice":"Análisis de datos registrados, sin prescribir entrenamientos. No se ha validado la calibración histórica ni la cobertura completa."}
    try:
        report=report_from_models(models,user.pk,today)
    except InputError:
        result["reasons"]=["Hay datos de perfil o actividades que requieren revisión; no se ha calculado un informe."]
        result["summary"]=None
        return result
    # Phase 25 unresolved: never expose derived TSS or classified zones as
    # verified results. Histogram samples are not elapsed seconds.
    windows={}
    for name in ("last_7","last_30","last_90"):
        w=report["native_windows"][name]
        windows[name]={"start":w["start"],"end":w["end"],"observed_sessions":w["observed_sessions"],
            "observed_minutes":round(w["observed_duration_s"]/60,1),
            "power_samples":w["power_histogram_classification"]["total_valid_channel_samples"],
            "hr_samples":w["hr_histogram_classification"]["total_valid_channel_samples"],
            "calendar_complete":False}
    recorded=models.Activity.objects.filter(user=user,date__gte=today-timedelta(days=90),date__lt=today).exclude(source="demo")
    archived=models.ActivitySeries.objects.filter(activity__in=recorded).count()
    result.update(status="analysis_only",summary={"windows":windows,
        "archive_coverage":{"recorded":recorded.count(),"archived":archived,
                            "integrity_verified":False},
        "excluded_open_day_sessions":report["quality"]["excluded_open_day_sessions"]},
        reasons=["No se interpreta la ausencia de actividad como descanso.",
                 "FTP, umbrales, sensores y temporización histórica pendientes de comprobación.",
                 "Consulta Recuperación Garmin y Revisión diaria para las observaciones autorizadas.",
                 "Los borradores solo se guardan mediante aceptación explícita."])
    if archived:
        # Cached only. Never decode an archive or write to the database during a request.
        from .activity_series import load_key
        from .physiology_load import report as load_report
        try:
            load=load_report(user,load_key(),today,cached_only=True,days=90)
            result["summary"]["observed_load"]=load
        except (ValueError,OSError):
            result["summary"]["observed_load"]={"status":"archive_key_unavailable"}
    return result


BLOCKER_LABELS={
        "history_not_confirmed":"Historial todavía no confirmado.",
        "calendar_not_confirmed":"Calendario todavía no revisado.",
        "recent_effort_not_reviewed":"Falta revisar los esfuerzos intensos recientes.",
        "recent_load_requires_review":"Falta revisar la carga reciente.",
        "current_symptoms_not_cleared":"Falta revisión del estado actual.",
        "wellbeing_incomplete":"Faltan sensaciones de hoy.",
        "wellbeing_review_required":"Las sensaciones de hoy requieren revisión.",
        "availability_missing_or_insufficient":"Falta disponibilidad semanal o diaria suficiente.",
        "recent_days_not_verified":"Falta verificar los últimos 14 días uno por uno.",
        "closed_week_not_verified":"Falta verificar la última semana de calendario cerrada.",
        "insufficient_recent_training":"Historial reciente insuficiente.",
        "insufficient_closed_week_training":"Historial semanal verificado insuficiente.",
        "existing_session_conflicts_with_race_buffer":"Hay sesiones que coinciden con el margen de una competición.",
        "existing_session_availability_conflict":"Hay sesiones que exceden la disponibilidad declarada.",
        "race_duration_unknown":"Falta la duración prevista de una competición de la próxima semana.",
        "multiple_races_same_day":"Hay varias competiciones el mismo día. Revisa si son duplicadas o incompatibles.",
        "race_availability_requires_review":"Falta revisar disponibilidad para competir.",
        "event_or_recovery_budget_requires_review":"Falta revisión de recuperación y volumen alrededor de la competición.",
    "no_remaining_budget":"No queda margen para añadir sesiones.",
    "no_available_days":"No hay días disponibles para nuevas sesiones.",
}


def planning_review(user,today):
    """Run the actual native planner in fail-closed review mode.

    The stored DB does not attest days, symptom clearance, load review, sensor
    identity or physiological calibration. Client flags cannot supply them.
    """
    from cycling_planner import plan_native
    result={"engine":VERSION,"status":"planning_review","mode":"read_only_native_planning",
            "plan_creation_enabled":False,"prescription_enabled":False,
            "automatic_save":False,"sessions":[],"plan":{"sessions":[]},
            "notice":"Esquema de temporada conceptual, no entrenamiento prescrito.",
            "blockers":[],"reasons":[],"season":[]}
    try:
        snapshot,planning,context,_,_=planning_inputs(user,today)
        native=plan_native(snapshot,user.pk,planning,[],context)
        if native["status"]!="blocked" or native["draft"]["sessions"]:
            raise InputError("Unexpected draft during review-only integration")
        result["blockers"]=native["blockers"]
        result["reasons"]=[BLOCKER_LABELS.get(b,"Revisión técnica adicional requerida.") for b in native["blockers"]]
        result["next_week_start"]=native["next_week_start"]
        result["next_week_end"]=native["next_week_end"]
        result["season"]=[{k:w[k] for k in ("week_start","week_end","focus","status")} for w in native["season"]["weeks"]]
        result["reasons"].append("Esta vista muestra las fases de temporada. En Preparar borrador semanal puedes revisar el volumen y las competiciones. Los pasos son de esfuerzo libre.")
    except InputError:
        result.update(status="blocked",blockers=["invalid_stored_context"],
                      reasons=["Los datos almacenados necesitan revisión antes de planificar."])
    return result


def planning_inputs(user,today):
    """Server-owned snapshot and validated planner inputs."""
    from cycling_planner.planner import DAYS
    from garmin_bridge.django_source import snapshot_from_models
    snapshot=snapshot_from_models(models,user.pk,today)
    p=snapshot["profile"] or {}
    availability={}
    # Validate using the same native adapter before projecting fields.
    from garmin_bridge import build_report
    report=build_report(snapshot,user.pk)
    for k,v in p.get("daily_limits",{}).items():
        availability[DAYS[int(k)]]=v
    for d in p.get("rest_days",[]):
        availability[DAYS[d]]=0
    start=today-timedelta(days=today.weekday())+timedelta(days=7)
    end=start+timedelta(days=6)
    existing=list(models.Workout.objects.filter(user_id=user.pk,date__range=(start,end))
                  .order_by("pk").values("id","date","minutes","title","description","steps","completed","actual_minutes","rpe","feedback")[:1001])
    if len(existing)>1000:raise InputError("Too many sessions")
    planning={"events":[{"id":str(e["id"]),"date":e["date"],
                        "discipline":native_discipline(e["discipline"]),
                        "priority":e["priority"],"estimated_minutes":None}
                       for e in snapshot["competitions"]],
              "weeks":26,
              "availability":{"weekly_minutes":round(p["weekly_hours"]*60) if p else None,
                              "daily_minutes":availability},
              "existing_sessions":[{"date":r["date"].isoformat(),"minutes":r["minutes"]} for r in existing],
              "athlete":{"has_power":p.get("has_power"),"has_hr":p.get("has_hr"),
                         "preference":{"unknown":"auto","power":"power","heart_rate":"hr","rpe":"rpe"}[p.get("intensity_preference","unknown")]},
              "calibration":{},"history_confirmed":False,"calendar_confirmed":False,
              "recent_hard_effort_reviewed":False,"recent_load_status":"unknown"}
    wb=snapshot["wellbeing"] or {}
    context={"date":today.isoformat(),"symptoms":"unknown",
             "wellbeing":{k:wb[k] for k in ("sleep","legs","stress","motivation") if wb.get(k) is not None}}
    return snapshot,planning,context,report,existing


# This is an expiring confirmation of the *displayed* dataset, not a medical
# clearance, a persisted plan, or proof of Garmin calendar completeness.
class StaleDraftReview(InputError):
    pass


def _review_fingerprint(snapshot,planning,context,existing):
    from django.core.serializers.json import DjangoJSONEncoder
    from django.utils.crypto import salted_hmac
    import json
    payload=json.dumps([snapshot,planning,context,existing],cls=DjangoJSONEncoder,sort_keys=True,separators=(",",":"))
    return salted_hmac("cycling-draft-input-v1",payload,algorithm="sha256").hexdigest()


def _review_days(report,today):
    monday=today-timedelta(days=today.weekday())
    start=min(today-timedelta(days=14),monday-timedelta(days=14))
    return [{"date":r["date"],"sessions":r["observed_sessions"],
             "minutes":round(r["observed_duration_s"]/60,1)}
            for r in report["native_daily"] if start.isoformat()<=r["date"]<today.isoformat()]


def prepare_draft(user,today):
    from django.core import signing
    from .interruption import state as interruption_state,PAUSE_NOTICE
    live=interruption_state(user,today)
    if live["status"]=="paused":
        return {"mode":"supervised_draft_preview","status":"blocked","reasons":[PAUSE_NOTICE],"sessions":[],
                "plan_creation_enabled":False,"prescription_enabled":False,"automatic_save":False}
    snapshot,planning,context,report,existing=planning_inputs(user,today)
    ticket=signing.dumps({"uid":user.pk,"date":today.isoformat(),
                          "fingerprint":_review_fingerprint(snapshot,planning,context,existing),
                          "interruption_revision":live["revision"]},
                         salt="cycling-draft-review-v1")
    options=recommend(user,snapshot,today,planning,existing,report["native_activities"])
    if live["status"]=="return_review":
        restrict_options(options,{"easy","deload"})
        options["suggested"]="open"
        options["reason"]="Vuelta supervisada: sesiones suaves dentro de los límites declarados."
    from .competition_preparation import reviewed_event_hints,route_cues
    from .structured import upcoming
    checklist=review_checklist(planning,context,report,existing,today)
    reviewed_event_hints(user,checklist.get("event_context"))
    near=upcoming(snapshot,today)
    if near:
        c=models.Competition.objects.filter(user=user,pk=near["id"]).only("route_profile").first()
        if c and c.route_profile:
            options["modality_context"]["route_cues"]=route_cues(c.route_profile)
    return {"weekly_context":weekly_context(user,today),"structure_options":options,
            **checklist,"ticket":ticket,"interruption":live}


def review_checklist(planning,context,report,existing,today):
    event=event_context(planning,today)
    if event:
        from cycling_planner.periodization import event_cap_hint
        event["cap_hint"]=event_cap_hint(today,report["native_activities"],planning["availability"],event)
    return {"event_context":event,"mode":"draft_checklist","status":"review_required",
            "days":_review_days(report,today),"availability":planning["availability"],
            "existing_sessions":[{"date":r["date"].isoformat(),"title":r["title"],"minutes":r["minutes"]} for r in existing],
            "competitions":[{"date":e["date"],"discipline":e["discipline"],"priority":e["priority"]}
                           for e in planning["events"] if e["date"]>=(today-timedelta(days=7)).isoformat()],
            "wellbeing":context["wellbeing"],"expires_in_seconds":900,
            "automatic_save":False,"prescription_enabled":False,"plan_creation_enabled":False}


def preview_draft(user,today,body):
    from django.core import signing
    from django.utils.crypto import constant_time_compare
    from cycling_planner import plan_native
    keys={"action","ticket","confirmed_dates","calendar_reviewed","efforts_reviewed","load_reviewed","symptoms_none"}
    if "structure" in body:keys.add("structure")
    if "event_review" in body:keys.add("event_review")
    if set(body)!=keys or body["action"]!="preview_draft":
        raise InputError("Solicitud no válida")
    ticket=body["ticket"]
    if not isinstance(ticket,str) or len(ticket)>2048:
        raise InputError("Revisión no válida")
    try:
        signed=signing.loads(ticket,salt="cycling-draft-review-v1",max_age=900)
    except signing.BadSignature:
        raise StaleDraftReview("Revisión caducada o no válida") from None
    if signed.get("uid")!=user.pk or signed.get("date")!=today.isoformat():
        raise StaleDraftReview("Revisión no válida")
    from .interruption import state as interruption_state
    if signed.get("interruption_revision")!=interruption_state(user,today)["revision"]:
        raise StaleDraftReview("Ha cambiado la pausa o la vuelta al entrenamiento")
    snapshot,planning,context,report,existing=planning_inputs(user,today)
    if not constant_time_compare(signed.get("fingerprint",""),_review_fingerprint(snapshot,planning,context,existing)):
        raise StaleDraftReview("Datos modificados")
    reviewed=apply_review(planning,context,report,today,body)
    native=plan_native(snapshot,user.pk,planning,reviewed,context)
    out={"status":native["status"],"mode":"supervised_draft_preview","engine":VERSION,
         "blockers":native["blockers"],"reasons":[BLOCKER_LABELS.get(b,"Revisión técnica adicional requerida.") for b in native["blockers"]],"sessions":[],"plan":{"sessions":[]},"automatic_save":False,
         "plan_creation_enabled":False,"prescription_enabled":False,"historical_calibration_verified":False,
         "calendar_source":"athlete_self_attestation","requires_human_review":True,
         "next_week_start":native["next_week_start"],"next_week_end":native["next_week_end"],
         "notice":"Borrador orientativo pendiente de revisión; no se guarda ni se envía al dispositivo."}
    if native["status"]=="draft_for_human_review":
        # No numerical targets or high-intensity plans until calibration and
        # validation. Defense in depth against a changed native contract.
        if native["target"]["mode"]!="rpe_open" or any(
            st["target"]!="open" or st["low"] is not None or st["high"] is not None
            for row in native["draft"]["sessions"] for st in row["steps"]):
            raise InputError("Objetivo no autorizado")
        from .scientific_acceptance import offer_draft
        out["basis"]=draft_basis(snapshot,native)
        out["draft_minutes"]=native["draft_minutes"]
        offer_draft(user,today,body,out,native["draft"]["sessions"],existing)
    return out


def apply_review(planning,context,report,today,body):
    apply_event_review(planning,today,body)
    days=_review_days(report,today)
    dates=body["confirmed_dates"]
    if not isinstance(dates,list) or len(dates)>20 or any(type(d) is not str for d in dates):
        raise InputError("Fechas no válidas")
    expected={r["date"] for r in days}
    if len(set(dates))!=len(dates) or not set(dates)<=expected:
        raise InputError("Fecha duplicada o fuera de revisión")
    flags=("calendar_reviewed","efforts_reviewed","load_reviewed","symptoms_none")
    if any(type(body[k]) is not bool for k in flags):
        raise InputError("Confirmaciones no válidas")
    # Selected dates are explicit self-attestations, not independently verified
    # device data. No blank date becomes an inferred rest.
    reviewed=[{"date":r["date"],"status":"complete" if r["sessions"] else "rest"}
              for r in days if r["date"] in dates]
    planning.update(history_confirmed=set(dates)==expected,calendar_confirmed=body["calendar_reviewed"],
                    recent_hard_effort_reviewed=body["efforts_reviewed"],
                    recent_load_status="stable_for_draft" if body["load_reviewed"] else "unknown")
    context["symptoms"]="none" if body["symptoms_none"] else "unknown"
    return reviewed
