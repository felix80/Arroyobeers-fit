"""Prospective accepted open-session plans and native daily review, no writes."""
from datetime import timedelta
from math import ceil
from django.core import signing
from django.utils.crypto import constant_time_compare, salted_hmac
from django.core.serializers.json import DjangoJSONEncoder
import json
from cycling_engine import InputError
from cycling_daily import evaluate_daily
from cycling_adaptive.adaptive import digest
from garmin_bridge.django_source import snapshot_from_models
from garmin_bridge import build_report
from . import models
from .adaptive_coach import _archive_digest
from .local_coach import StaleDraftReview
from .garmin_wellness import current_recovery_report
SALT="cycling-daily-review-v1"
KINDS={"Resistencia aeróbica suave":"endurance","Recuperación suave":"recovery","Tempo":"hard","Umbral":"hard","VO₂max":"hard"}
FLAGS=("calendar_reviewed","other_load_reviewed","subjective_reviewed","performance_reviewed",
       "event_reviewed","missed_reviewed","unlinked_reviewed","equipment_reviewed","symptoms_none")
WORKOUT_FIELDS=("id","date","minutes","title","description","steps")
DAY_NAMES=("mon","tue","wed","thu","fri","sat","sun")


def workout_hash(row):
    return digest([str(row["id"]),str(row["date"]),row["minutes"],row["title"],row["description"],row["steps"]])


def archive_daily_plan(user,week,existing,created,acceptance_digest):
    # Existing manual workouts have no prospectively approved open-session
    # classification. Never infer it from their name or numeric targets.
    if len(existing)!=len(created) or {r["id"] for r in existing}!=set(created):return None
    rows=[]
    for r in existing:
        if r["title"] not in KINDS:return None
        rows.append({"id":str(r["id"]),"date":str(r["date"]),"minutes":r["minutes"],
                     "kind":KINDS[r["title"]],"workout_fingerprint":workout_hash(r)})
    return {"owner_id":user.pk,"id":"accepted-"+week.isoformat(),"revision":1,"week_start":str(week),
            "weekly_cap_minutes":sum(r["minutes"] for r in rows),
            "source_decision_fingerprint":acceptance_digest,"sessions":rows}


def _state(user,today):
    from .interruption import state as interruption_state
    pause=interruption_state(user,today)
    if pause["status"]!="normal":
        return None,"Pausa o vuelta supervisada activa. Revisa las sesiones existentes en Calendario; no se modifican automáticamente."
    start=today-timedelta(days=today.weekday())
    baseline=models.ScientificPlanBaseline.objects.filter(superseded_at__isnull=True,user=user,week_start=start).first()
    if baseline is None or baseline.content.get("source")!="scientific_draft" or not baseline.content.get("daily_plan"):
        return None,"No existe una referencia diaria prospectiva de sesiones suaves compatibles para esta semana."
    if baseline.captured_on>=start or not constant_time_compare(baseline.content_digest,
                    _archive_digest(user.pk,start,baseline.captured_on,baseline.content)):
        return None,"La referencia semanal no es válida."
    from .daily_acceptance import effective_plan
    plan,chain=effective_plan(baseline,today)
    calendar=list(models.Workout.objects.filter(user=user,date__range=(start,start+timedelta(days=6))).order_by("id")
             .values(*WORKOUT_FIELDS,"completed","actual_minutes","linked_activity_id","rpe","feedback")[:101])
    live={str(r["id"]):workout_hash(r) for r in calendar}
    approved={r["id"]:r["workout_fingerprint"] for r in plan["sessions"]}
    if live!=approved:
        return None,"El calendario ha cambiado respecto a la referencia original. No se adapta una sesión modificada o borrada."
    snapshot=snapshot_from_models(models,user.pk,today)
    report=build_report(snapshot,user.pk)
    p=snapshot["profile"]
    # Reuse the validated bridge ordering and real DB IDs; no reconstructed
    # streams, inferred discipline, historical thresholds or TSS.
    raw=sorted((r for r in snapshot["activities"] if r["date"]<str(today) and r["source"]!="demo"),key=lambda r:(r["date"],r["id"]))
    native=report["native_activities"]
    if len(raw)!=len(native) or any(r["date"]!=n["date"] for r,n in zip(raw,native)):raise InputError("Invalid native mapping")
    activities=[{"id":str(r["id"]),"date":n["date"],"duration_s":ceil(n["duration_s"]),"discipline":"other"} for r,n in zip(raw,native)]
    days=[{"date":r["date"],"sessions":r["observed_sessions"],"minutes":round(r["observed_duration_s"]/60,1)}
          for r in report["native_daily"] if str(today-timedelta(days=14))<=r["date"]<str(today)]
    events=[{"id":str(e["id"]),"date":e["date"],"discipline":"mtb_other" if e["discipline"]=="mtb" else e["discipline"],
            "priority":e["priority"],"estimated_minutes":None} for e in snapshot["competitions"]]
    available=None;weekly=None
    if p:
        available=0 if today.weekday() in p["rest_days"] else p["daily_limits"].get(str(today.weekday()))
        weekly=round(float(p["weekly_hours"])*60)
    wb={k:v for k,v in (snapshot["wellbeing"] or {}).items() if k in ("sleep","legs","stress","motivation") and v is not None}
    started=bool(report["quality"]["excluded_open_day_sessions"] or any(
        r["date"]==today and (r["completed"] or r["actual_minutes"] is not None or r["linked_activity_id"] is not None or r["rpe"] is not None or r["feedback"]) for r in calendar))
    recovery=current_recovery_report(user,today)
    fp=salted_hmac(SALT,json.dumps([baseline.content_digest,chain,snapshot,calendar,recovery,pause["revision"]],cls=DjangoJSONEncoder,sort_keys=True,separators=(",",":")),algorithm="sha256").hexdigest()
    return dict(plan=plan,calendar=calendar,baseline=baseline,snapshot=snapshot,activities=activities,days=days,
                events=events,available=available,weekly=weekly,wb=wb,started=started,recovery=recovery,fingerprint=fp),None


def prepare_daily(user,today):
    state,reason=_state(user,today)
    out={"mode":"daily_adaptation","status":"blocked","as_of":str(today),"proposal":None,"automatic_save":False}
    if state is None:return {**out,"reasons":[reason]}
    past=[r for r in state["calendar"] if r["date"]<today]
    today_rows=[r for r in state["calendar"] if r["date"]==today]
    from .wellbeing import history_declines
    return {**out,"status":"review_required","subjective_history_decline_count":len(history_declines(user,today)),"ticket":signing.dumps({"uid":user.pk,"date":str(today),"fp":state["fingerprint"]},salt=SALT),
            "days":state["days"],"wellbeing":state["wb"],"available_minutes":state["available"],"weekly_minutes":state["weekly"],
            "started":state["started"],"recovery_available":state["recovery"] is not None,
            "today_sessions":[{"id":str(r["id"]),"title":r["title"],"minutes":r["minutes"]} for r in today_rows],
            "past_sessions":[{"id":str(r["id"]),"title":r["title"],"date":str(r["date"]),"minutes":r["minutes"]} for r in past],
            "observed_activities":[{"id":str(a["id"]),"date":a["date"],"title":a["title"],"minutes":a["minutes"]}
                  for a in state["snapshot"]["activities"] if str(state["baseline"].week_start)<=a["date"]<str(today) and a["source"]!="demo"],
            "events":state["events"],"expires_in_seconds":900}


class _CurrentRecovery:
    """In-memory server-owned snapshot; no fabricated review or device comparability."""
    def __init__(self,uid,report,today):self.uid=uid;self.report=report;self.today=today
    def read(self,uid,as_of,*,consented):
        if uid!=self.uid or as_of!=str(self.today) or consented is not True:raise InputError("Invalid recovery scope")
        return {"revision":self.today.toordinal(),"report":self.report} if self.report else None


def preview_daily(user,today,body):
    keys={"action","ticket","confirmed_dates","session_outcomes","today_state","load_status","recovery_mode","reduction_cap_minutes",*FLAGS}
    if set(body)!=keys or any(type(body[k]) is not bool for k in FLAGS):raise InputError("Invalid review")
    token=body["ticket"]
    if not isinstance(token,str) or len(token)>2048:raise InputError("Invalid ticket")
    try:signed=signing.loads(token,salt=SALT,max_age=900)
    except signing.BadSignature:raise StaleDraftReview("Expired daily review") from None
    state,reason=_state(user,today)
    if state is None or signed.get("uid")!=user.pk or signed.get("date")!=str(today) or not constant_time_compare(signed.get("fp",""),state["fingerprint"]):
        raise StaleDraftReview("Changed daily review")
    dates=body["confirmed_dates"]
    expected={d["date"] for d in state["days"]}
    if not isinstance(dates,list) or len(dates)>14 or any(type(d) is not str for d in dates) or len(set(dates))!=len(dates) or not set(dates)<=expected:raise InputError("Invalid dates")
    outcomes=body["session_outcomes"]
    if not isinstance(outcomes,list) or len(outcomes)>100 or any(not isinstance(r,dict) or not isinstance(r.get("activity_ids"),list) or len(r["activity_ids"])>100 for r in outcomes):raise InputError("Invalid outcomes")
    p=state["snapshot"]["profile"]
    src={"as_of":str(today),"activities":state["activities"],
         "days":[{"date":d["date"],"status":"complete" if d["sessions"] else "rest"} for d in state["days"] if d["date"] in dates],
         "context":{"date":str(today),"symptoms":"none" if body["symptoms_none"] else "unknown","wellbeing":state["wb"]}}
    if p:src["athlete"]={"has_power":p["has_power"] is True,"has_hr":p["has_hr"] is True,"preference":"rpe"}
    review={k:body[k] for k in FLAGS if k!="symptoms_none"}
    review.update(date=str(today),plan_revision=state["plan"]["revision"],today_state="already_trained" if state["started"] else body["today_state"],
                  available_minutes=state["available"],weekly_available_minutes=state["weekly"],
                  load_status=body["load_status"],recovery_mode=body["recovery_mode"],session_outcomes=outcomes,
                  reduction_cap_minutes=body["reduction_cap_minutes"])
    plan=state["plan"]
    native=evaluate_daily({"analysis_input":src,"plan":plan,"events":state["events"],"review":review,"recovery_review":None,"physiology_request":{}},
                          user.pk,training_owner_id=user.pk,
                          approval={"owner_id":user.pk,"plan_fingerprint":digest(plan),"approved":True,"source_status":"accepted_scientific_mixed_draft"},
                          store=_CurrentRecovery(user.pk,state["recovery"],today),consented=state["recovery"] is not None)
    if native["proposal"] and (native["proposal"]["kind"] not in ("endurance","recovery") or body["recovery_mode"]!="manual"):raise InputError("Unexpected candidate")
    out={"mode":"daily_adaptation_preview","status":"review_only","as_of":str(today),
            **{k:native[k] for k in ("action","proposal","blockers","review_flags","budget","automatic_save","prescription_enabled","no_rescheduling_or_makeup")},
            "recovery_unknown":native["recovery"]["unknown"],"notice":"Revisión de duración y sensaciones declaradas. Ningún cambio se guarda; no hay autorización fisiológica, aumento ni recolocación de sesiones."}

    from .daily_acceptance import offer_daily
    offer_daily(user,today,state,body,native,out)
    return out
