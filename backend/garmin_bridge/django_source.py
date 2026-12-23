"""Read-only ORM projection; no Django imports here, so schema can be tested independently."""
from datetime import date,timedelta
from .adapter import build_report
from cycling_engine import InputError

FIELDS={
 "Profile":("user_id","ftp","experience","has_power","has_hr","has_trainer","training_venues","preferred_discipline","intensity_preference","weekly_hours","rest_days","daily_limits"),
 "Activity":("user_id","id","title","date","minutes","distance_km","elevation_m","duration_seconds","normalized_power","ftp_at_activity","source","power_summary","heart_rate_summary","garmin_activity_id","file_digest"),
 "FTPRecord":("user_id","date","watts"),
 "HRThresholdRecord":("user_id","date","vt1_bpm","vt2_bpm"),
 "Competition":("user_id","id","date","discipline","distance_km","elevation_m","priority"),
 "Wellbeing":("user_id","date","sleep","legs","stress","motivation"),
}
def snapshot_from_models(models, user_id, as_of):
    if type(user_id) is not int or user_id<=0:raise InputError("Cuenta no válida")
    if type(as_of) is not date:raise InputError("Fecha local no válida")
    start=as_of-timedelta(days=90)
    def fetch(name,limit=1000,**filters):
        rows=list(getattr(models,name).objects.filter(user_id=user_id,**filters).order_by("pk").values(*FIELDS[name])[:limit+1])
        if len(rows)>limit:raise InputError("Límite de registros excedido: "+name)
        out=[]
        for row in rows:
            r=dict(row)
            if type(r.get("date")) is date:r["date"]=r["date"].isoformat()
            out.append(r)
        return out
    def one(name,**filters):
        rows=fetch(name,1,**filters)
        return rows[0] if rows else None
    return {"schema":"arroyobeers-v0.22.0-summary","as_of":as_of.isoformat(),
        "profile":one("Profile"),"activities":fetch("Activity",date__gte=start,date__lte=as_of),
        "ftp_history":fetch("FTPRecord",limit=5000,date__lte=as_of),
        "hr_history":fetch("HRThresholdRecord",limit=5000,date__lte=as_of),
        "competitions":fetch("Competition",date__gte=start),"wellbeing":one("Wellbeing",date=as_of)}

def report_from_models(models,user_id,as_of):
    return build_report(snapshot_from_models(models,user_id,as_of),user_id)
