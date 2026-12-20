"""Phase 31: sole local coach entrypoint, scientific read-only bridge.

No old session generator, no fallback, no plan persistence. A later phase
must implement review and authorization gates before enabling candidates.
"""
from datetime import timedelta
from cycling_engine import InputError
from garmin_bridge.django_source import report_from_models
from . import models

VERSION="0.28.0"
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
    result.update(status="analysis_only",summary={"windows":windows,
        "excluded_open_day_sessions":report["quality"]["excluded_open_day_sessions"]},
        reasons=["No se interpreta la ausencia de actividad como descanso.",
                 "FTP, umbrales, sensores y temporización histórica pendientes de comprobación.",
                 "Sueño y VFC de Garmin aún no sincronizados por este módulo.",
                 "La creación de entrenamientos está desactivada hasta la revisión supervisada."])
    return result


def planning_review(user,today):
    """Run the actual native planner in fail-closed review mode.

    The stored DB does not attest days, symptom clearance, load review, sensor
    identity or physiological calibration. Client flags cannot supply them.
    """
    from cycling_planner import plan_native
    from cycling_planner.planner import DAYS
    from garmin_bridge.django_source import snapshot_from_models
    result={"engine":VERSION,"status":"planning_review","mode":"read_only_native_planning",
            "plan_creation_enabled":False,"prescription_enabled":False,
            "automatic_save":False,"sessions":[],"plan":{"sessions":[]},
            "notice":"Esquema de temporada conceptual, no entrenamiento prescrito.",
            "blockers":[],"reasons":[],"season":[]}
    labels={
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
        "race_availability_requires_review":"Falta revisar disponibilidad para competir.",
        "event_or_recovery_budget_requires_review":"Falta revisión de recuperación y volumen alrededor de la competición.",
    }
    try:
        snapshot=snapshot_from_models(models,user.pk,today)
        p=snapshot["profile"] or {}
        availability={}
        # Validate using the same native adapter before projecting fields.
        from garmin_bridge import build_report
        build_report(snapshot,user.pk)
        for k,v in p.get("daily_limits",{}).items():
            availability[DAYS[int(k)]]=v
        for d in p.get("rest_days",[]):
            availability[DAYS[d]]=0
        start=today-timedelta(days=today.weekday())+timedelta(days=7)
        end=start+timedelta(days=6)
        existing=list(models.Workout.objects.filter(user_id=user.pk,date__range=(start,end))
                      .order_by("pk").values("date","minutes")[:1001])
        if len(existing)>1000:raise InputError("Too many sessions")
        planning={"events":[{"id":str(e["id"]),"date":e["date"],
                            "discipline":"mtb_other" if e["discipline"]=="mtb" else e["discipline"],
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
        native=plan_native(snapshot,user.pk,planning,[],context)
        if native["status"]!="blocked" or native["draft"]["sessions"]:
            raise InputError("Unexpected draft during review-only integration")
        result["blockers"]=native["blockers"]
        result["reasons"]=[labels.get(b,"Revisión técnica adicional requerida.") for b in native["blockers"]]
        result["next_week_start"]=native["next_week_start"]
        result["next_week_end"]=native["next_week_end"]
        result["season"]=[{k:w[k] for k in ("week_start","week_end","focus","status")} for w in native["season"]["weeks"]]
        result["reasons"].append("Calibración histórica y sensores pendientes; no se asignan vatios, zonas ni volúmenes.")
    except InputError:
        result.update(status="blocked",blockers=["invalid_stored_context"],
                      reasons=["Los datos almacenados necesitan revisión antes de planificar."])
    return result
