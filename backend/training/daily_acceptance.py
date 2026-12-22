"""Explicit commit of a recomputed native daily reduction; immutable audit."""
from copy import deepcopy
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import IntegrityError,OperationalError,transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework.exceptions import ValidationError
from cycling_engine import InputError
from cycling_adaptive.adaptive import digest
from cycling_planner.planner import session
from .local_coach import StaleDraftReview
from .models import ScientificDailyAmendment,ScientificPlanBaseline,Workout
from .workout_fit import validate_steps

SALT="cycling-daily-acceptance-v1"
FIELDS=("id","date","minutes","title","description","steps")


def _hash(value):
    try:return digest(value)
    except (ValueError,TypeError,OverflowError):raise InputError("Invalid daily offer") from None


def _record_hash(baseline,day,content):
    return _hash([baseline.user_id,baseline.content_digest,str(day),content])


def _workout(row):
    return {**{k:deepcopy(row[k]) for k in FIELDS},"id":str(row["id"]),"date":str(row["date"])}


def _check_session(row,kind):
    from .daily_adaptation import KINDS
    if set(row)!=set(FIELDS) or KINDS.get(row["title"])!=kind or type(row["minutes"]) is not int or not 20<=row["minutes"]<=180:
        raise InputError("Invalid open session")
    try:steps=validate_steps(row["steps"],row["minutes"],allow_empty=False)
    except ValidationError:raise InputError("Invalid open steps") from None
    if kind=="hard":
        target="open" if row["title"]=="Aceleraciones controladas" else "power"
        if not any(s["intensity"]=="interval" for s in steps) or any(s["target"]!=target for s in steps):
            raise InputError("Invalid interval session")
        return
    if [s["intensity"] for s in steps]!=["warmup","active" if kind=="endurance" else "recovery","cooldown"]:raise InputError("Unexpected easy steps")
    if [s["target"] for s in steps] not in (["open"]*3,["power"]*3,["open","heart_rate","open"]):raise InputError("Unexpected targets")


def effective_plan(baseline,today):
    """Replay only the validated immutable amendment chain; never infer edits."""
    from .daily_adaptation import workout_hash
    plan=deepcopy(baseline.content["daily_plan"])
    chain=[]
    for rec in ScientificDailyAmendment.objects.filter(baseline=baseline):
        c=rec.content
        if rec.date>today or not constant_time_compare(rec.content_digest,_record_hash(baseline,rec.date,c)):
            raise InputError("Invalid daily amendment")
        if c.get("previous_plan_digest")!=_hash(plan) or c.get("action") not in ("shorten","cancel","replace"):raise InputError("Broken daily amendment chain")
        before=c["before"];after=c["after"]
        old=next((r for r in plan["sessions"] if r["id"]==before["id"]),None)
        if old is None or old["date"]!=str(rec.date) or workout_hash(before)!=old["workout_fingerprint"]:raise InputError("Invalid previous daily session")
        _check_session(before,old["kind"])
        if c["action"] in ("shorten","replace"):
            if after is None or after["id"]!=old["id"] or after["date"]!=old["date"] or after["minutes"]>=old["minutes"]:raise InputError("Invalid amended session")
            if c["action"]=="replace":
                if old["kind"]!="hard" or any(s["target"]!="open" for s in after["steps"]):raise InputError("Invalid replacement")
                old["kind"]="recovery"
            elif old["kind"]=="hard":raise InputError("Cannot shorten intervals")
            _check_session(after,old["kind"])
            old.update(minutes=after["minutes"],workout_fingerprint=workout_hash(after))
        else:
            if after is not None:raise InputError("Invalid cancelled session")
            plan["sessions"].remove(old)
        plan["weekly_cap_minutes"]-=before["minutes"]-(after["minutes"] if after else 0)
        plan["revision"]+=1
        chain.append(rec.content_digest)
    return plan,chain


def _change(state,today,review,native):
    if (review["recovery_mode"]!="manual" or native["blockers"] or native["review_flags"] or state["started"]
            or review["today_state"]!="not_started_confirmed" or ScientificDailyAmendment.objects.filter(baseline=state["baseline"],date=today).exists()):
        return None
    rows=[r for r in state["calendar"] if r["date"]==today]
    if len(rows)!=1:return None
    row=rows[0];before=_workout(row)
    planrow=next(r for r in state["plan"]["sessions"] if r["id"]==before["id"])
    _check_session(before,planrow["kind"])
    if native["action"]=="replace_hard_with_recovery_for_review":
        proposal=native["proposal"]
        cap=proposal["minutes_cap"]
        if (planrow["kind"]!="hard" or proposal["session_id"]!=before["id"] or
            review["reduction_cap_minutes"] is None or not 20<=cap<before["minutes"]):
            raise InputError("Invalid recovery replacement")
        after={"id":before["id"],**session(today,cap,"recovery",{"mode":"rpe_open","ftp_w":None})}
        _check_session(after,"recovery")
        return {"action":"replace","before":before,"after":after,"reason_codes":["explicit_interval_replacement"]}
    if native["action"]=="shorten_easy_for_review":
        p=native["proposal"]
        if p["session_id"]!=before["id"] or p["workout_fingerprint"]!=planrow["workout_fingerprint"] or p["kind"]!=planrow["kind"] or not 20<=p["minutes_cap"]<before["minutes"]:raise InputError("Unexpected reduction")
        rebuilt=session(today,p["minutes_cap"],p["kind"],{"mode":"rpe_open","ftp_w":None})
        rebuilt["description"]=before["description"] if before["title"]==rebuilt["title"] else (
            "Sesión específica sustituida por rodaje suave; no es una evaluación comparable.")
        rebuilt["steps"]=[dict(old,seconds=new["seconds"]) for old,new in zip(before["steps"],rebuilt["steps"])]
        after={"id":before["id"],**rebuilt}
        _check_session(after,planrow["kind"])
        reasons=[]
        cap=p["minutes_cap"]
        if review["reduction_cap_minutes"]==cap:reasons.append("explicit_daily_cap")
        if native["budget"]["available_today_minutes"]==cap:reasons.append("daily_availability")
        if native["budget"]["remaining_today_minutes"]==cap:reasons.append("remaining_weekly_budget")
        if not reasons:raise InputError("Missing reduction basis")
        return {"action":"shorten","before":before,"after":after,"reason_codes":reasons}
    if native["action"]=="review_cancel_session" and review["reduction_cap_minutes"]==0 and native["proposal"] is None:
        return {"action":"cancel","before":before,"after":None,"reason_codes":["explicit_zero_daily_cap"]}
    return None


def offer_daily(user,today,state,review,native,out):
    change=_change(state,today,review,native)
    out["can_accept"]=False
    if change is None:return
    offer={"uid":user.pk,"date":str(today),"baseline":state["baseline"].pk,
           "review_digest":_hash(review),"change_digest":_hash(change)}
    out.update(can_accept=True,daily_offer=signing.dumps(offer,salt=SALT),change=change,expires_in_seconds=900)


def _receipt(rec,already=False):
    c=rec.content
    return {"mode":"accepted_daily_adaptation","status":"already_accepted" if already else "accepted",
            "as_of":str(rec.date),"action":c["action"],"before_minutes":c["before"]["minutes"],
            "after_minutes":c["after"]["minutes"] if c["after"] else 0,"workout_id":c["before"]["id"],
            "automatic_save":False,"prescription_enabled":False,"reason_codes":c["reason_codes"],
            "notice":"Adaptación registrada. Descarga de nuevo el FIT actualizado desde Calendario si procede. No se envía al dispositivo ni se elimina un FIT ya copiado."}


def accept_daily(user,today,body):
    from .daily_adaptation import preview_daily,_state,workout_hash
    if set(body)!={"action","offer","review","confirm"} or body["confirm"] is not True:raise InputError("Explicit confirmation required")
    token=body["offer"];review=body["review"]
    if not isinstance(token,str) or len(token)>2048 or not isinstance(review,dict) or review.get("action")!="preview_daily":raise InputError("Invalid daily offer")
    try:signed=signing.loads(token,salt=SALT,max_age=900)
    except signing.BadSignature:raise StaleDraftReview("Expired daily offer") from None
    if signed.get("uid")!=user.pk or signed.get("date")!=str(today) or not constant_time_compare(signed.get("review_digest",""),_hash(review)):
        raise StaleDraftReview("Changed daily offer")
    offer_digest=_hash(signed)
    try:
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=user.pk)
            baseline=ScientificPlanBaseline.objects.filter(superseded_at__isnull=True,pk=signed.get("baseline"),user=user).first()
            if baseline is None:raise StaleDraftReview("Invalid baseline")
            existing=ScientificDailyAmendment.objects.filter(baseline=baseline,date=today).first()
            if existing:
                if existing.content.get("offer_digest")==offer_digest and constant_time_compare(existing.content_digest,_record_hash(baseline,today,existing.content)):
                    return _receipt(existing,True)
                raise StaleDraftReview("Daily adaptation already accepted")
            if timezone.localdate()!=today:raise StaleDraftReview("Date changed")
            state,_=_state(user,today)
            if state is None or state["baseline"].pk!=baseline.pk:raise StaleDraftReview("Changed baseline")
            result=preview_daily(user,today,review)
            if not result.get("can_accept") or not constant_time_compare(signed.get("change_digest",""),_hash(result["change"])):
                raise StaleDraftReview("Changed daily review")
            change=result["change"];before=change["before"];after=change["after"]
            w=Workout.objects.select_for_update().filter(pk=before["id"],user=user,date=today).first()
            if w is None or workout_hash({k:getattr(w,k) for k in FIELDS})!=workout_hash(before) or w.completed or w.actual_minutes is not None or w.linked_activity_id or w.rpe is not None or w.feedback:
                raise StaleDraftReview("Changed or started workout")
            if after:
                for k in ("minutes","title","description","steps"):setattr(w,k,after[k])
                w.save(update_fields=["minutes","title","description","steps"])
            else:w.delete()
            content={**change,"offer_digest":offer_digest,"previous_plan_digest":_hash(state["plan"])}
            rec=ScientificDailyAmendment.objects.create(baseline=baseline,date=today,content=content,content_digest=_record_hash(baseline,today,content))
            updated,_=_state(user,today)
            if updated is None or updated["started"] or updated["snapshot"]!=state["snapshot"] or updated["recovery"]!=state["recovery"] or timezone.localdate()!=today:
                raise StaleDraftReview("Changed inputs during acceptance")
            return _receipt(rec)
    except (IntegrityError,OperationalError):
        raise StaleDraftReview("Concurrent write; repeat review") from None
