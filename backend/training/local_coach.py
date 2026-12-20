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
