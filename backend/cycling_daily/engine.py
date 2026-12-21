"""Daily review of an already approved plan. No writes, new intervals or automatic clearance."""
from copy import deepcopy
from datetime import timedelta
from math import ceil,fsum
import re
from cycling_engine.metrics import InputError,obj,arr,boolean,integer,iso_date,number
from cycling_analysis import analyze
from cycling_adaptive.adaptive import review_context,digest
from cycling_planner.planner import events
from cycling_recovery.description import describe
from cycling_physiology import evaluate as physiology
from .support import quality,hash_obj
from garmin_ingest.store import owner

VERSION="0.18.0"
EASY={"endurance","recovery"}
KINDS=EASY|{"hard","other","competition"}
def exact(d,fields,name):
    d=obj(d,name)
    if set(d)!=set(fields.split()):raise InputError(name+": unexpected/missing fields")
    return d
def ident(x):
    if not isinstance(x,str) or not x.strip() or len(x)>150:raise InputError("invalid identifier")
    return x
def fp(x):
    if not isinstance(x,str) or not re.fullmatch("[0-9a-f]{64}",x):raise InputError("invalid fingerprint")
    return x
def whole(x,name,lo=0,hi=10080):
    if type(x) is not int:raise InputError(name+": integer required")
    return integer(x,name,minimum=lo,maximum=hi)

def plan_from_weekly(decision,uid,*,plan_id,revision,weekly_cap_minutes,approved,additional_sessions=()):
    """Trusted backend helper. Approval must be a real human approval, not a client flag.
    The input decision must be obtained internally, not an arbitrary JSON from the app.
    """
    owner(uid)
    if approved is not True or decision.get("status")!="candidate_for_human_review" or decision.get("blockers"):raise InputError("unapproved weekly decision")
    candidate=obj(decision.get("candidate"),"candidate")
    if hash_obj(candidate)!=fp(decision.get("candidate_fingerprint")):raise InputError("candidate fingerprint mismatch")
    rows=[]
    for i,r in enumerate(arr(candidate.get("sessions"),"sessions")):
        d=iso_date(r.get("date"),"date")
        k="recovery" if r.get("title")=="Recuperación suave" else "endurance" if r.get("title")=="Resistencia aeróbica suave" else "hard"
        rows.append({"id":f"{ident(plan_id)}-{i+1}","date":str(d),"minutes":whole(r.get("minutes"),"minutes",1,1440),"kind":k,"workout_fingerprint":hash_obj(r)})
    return {"owner_id":uid,"id":plan_id,"revision":whole(revision,"revision",1,2**31-1),
        "week_start":decision["target_week"]["start"],"weekly_cap_minutes":whole(weekly_cap_minutes,"weekly cap"),
        "source_decision_fingerprint":fp(decision["decision_fingerprint"]),"sessions":rows+deepcopy(list(additional_sessions))}

def read_plan(plan,uid,today,approval):
    p=exact(plan,"owner_id id revision week_start weekly_cap_minutes source_decision_fingerprint sessions","plan")
    if owner(p["owner_id"])!=uid:raise InputError("foreign plan")
    ident(p["id"]);whole(p["revision"],"revision",1,2**31-1);fp(p["source_decision_fingerprint"])
    start=today-timedelta(days=today.weekday())
    if iso_date(p["week_start"],"week start")!=start:raise InputError("plan must cover current week")
    cap=whole(p["weekly_cap_minutes"],"approved weekly cap")
    a=exact(approval,"owner_id plan_fingerprint approved source_status","trusted approval")
    if owner(a["owner_id"])!=uid or a["approved"] is not True or a["source_status"] not in ("candidate_for_human_review","accepted_scientific_open_draft","accepted_scientific_easy_draft","accepted_scientific_mixed_draft") or fp(a["plan_fingerprint"])!=digest(p):raise InputError("unapproved or changed plan")
    ss={};daily={}
    for s in arr(p["sessions"],"sessions"):
        s=exact(s,"id date minutes kind workout_fingerprint","session")
        sid=ident(s["id"]);d=iso_date(s["date"],"date")
        if sid in ss or not start<=d<=start+timedelta(days=6):raise InputError("duplicate or out-of-week session")
        if s["kind"] not in KINDS:raise InputError("unknown workout kind")
        fp(s["workout_fingerprint"]);whole(s["minutes"],"minutes",1,1440)
        ss[sid]=s;daily[d]=daily.get(d,0)+s["minutes"]
    if len(ss)>100 or any(v>1440 for v in daily.values()) or sum(daily.values())>cap:raise InputError("approved plan exceeds cap")
    if a["source_status"] in ("accepted_scientific_open_draft","accepted_scientific_easy_draft") and any(s["kind"] not in EASY for s in ss.values()):raise InputError("app approval limited to easy sessions")
    return p,ss,start

def recovery_state(store,uid,today,mode,review,consented):
    if mode not in ("garmin","manual"):raise InputError("unknown recovery mode")
    if type(consented) is not bool:raise InputError("invalid consent")
    if store is not None and owner(store.uid)!=uid:raise InputError("foreign recovery store")
    if mode=="manual":
        if review is not None:raise InputError("manual mode cannot use Garmin review")
        return {"mode":mode,"warnings":[],"unknown":["wearable_recovery_not_used"],"revision":None}
    snap=store.read(uid,str(today),consented=True) if consented and store is not None else None
    r=obj(review or {},"recovery review")
    if set(r)-{"date","snapshot_revision","device_context_reviewed","schema_validated","load_and_recovery_reviewed","hrv_margin_ms","sleep_margin_minutes","resting_hr_margin_bpm"}:raise InputError("unknown recovery review field")
    revision=r.get("snapshot_revision")
    if revision is not None:whole(revision,"recovery revision",1,2**31-1)
    current=bool(r) and iso_date(r.get("date"),"recovery date")==today and snap is not None and revision==snap["revision"]
    context=boolean(r.get("device_context_reviewed",False),"device context")
    schema=boolean(r.get("schema_validated",False),"schema")
    joint=boolean(r.get("load_and_recovery_reviewed",False),"joint review")
    desc=describe(snap["report"] if snap else None,str(today),current and context)
    warnings=[];unknown=[]
    for signal in desc["signals"]:
        (unknown if signal.endswith("_missing") else warnings).append(signal)
    if not current or not schema or not joint:unknown.append("current_wearable_review_missing")
    if not snap:unknown.append("wearable_unavailable_or_not_consented")
    for stream,key,hi,factor in (("hrv","hrv_margin_ms",1000,1),("sleep","sleep_margin_minutes",1440,60),("daily","resting_hr_margin_bpm",300,1)):
        margin=None if r.get(key) is None else number(r[key],key,minimum=0.000001,maximum=hi)*factor
        change=desc["metrics"].get(stream,{}).get("change")
        if margin is None:unknown.append(stream+"_margin_missing")
        elif change is not None and ((stream=="hrv" and abs(change)>=margin) or (stream=="sleep" and change<=-margin) or (stream=="daily" and change>=margin)):
            warnings.append(stream+"_change_requires_review")
    return {"mode":mode,"warnings":sorted(set(warnings)),"unknown":sorted(set(unknown)),"revision":snap["revision"] if snap else None,"observations":desc}

def evaluate_daily(payload,expected_user_id,*,training_owner_id,approval,store=None,consented=False):
    """Pure review. Backend establishes identities, reviews and approved plan hash.
    Today's activities must be checked separately: analysis only accepts closed days.
    """
    uid=owner(expected_user_id)
    if owner(training_owner_id)!=uid:raise InputError("foreign training owner")
    x=exact(payload,"analysis_input plan events review recovery_review physiology_request","payload")
    src=deepcopy(obj(x["analysis_input"],"analysis"))
    today=iso_date(src.get("as_of"),"as_of")
    p,ss,start=read_plan(x["plan"],uid,today,approval)
    ev=events(x["events"])
    if src.get("events") not in (None,[]):raise InputError("event calendar must have single source")
    src["events"]=[{"date":str(v["date"]),"discipline":v["discipline"]} for v in ev]
    r=exact(x["review"],"date plan_revision today_state available_minutes weekly_available_minutes calendar_reviewed other_load_reviewed load_status recovery_mode subjective_reviewed performance_reviewed event_reviewed missed_reviewed unlinked_reviewed equipment_reviewed session_outcomes reduction_cap_minutes","daily review")
    if iso_date(r["date"],"review date")!=today or whole(r["plan_revision"],"plan revision",1,2**31-1)!=p["revision"]:raise InputError("stale daily review")
    for key in ("calendar_reviewed","other_load_reviewed","subjective_reviewed","performance_reviewed","event_reviewed","missed_reviewed","unlinked_reviewed","equipment_reviewed"):boolean(r[key],key)
    if r["today_state"] not in ("not_started_confirmed","already_trained","unknown"):raise InputError("invalid current day state")
    if r["load_status"] not in ("stable_for_draft","fatigue_review","unknown"):raise InputError("invalid load review")
    available=None if r["available_minutes"] is None else whole(r["available_minutes"],"availability",0,1440)
    weekly=None if r["weekly_available_minutes"] is None else whole(r["weekly_available_minutes"],"weekly availability")
    reduction=None if r["reduction_cap_minutes"] is None else whole(r["reduction_cap_minutes"],"reduction cap",0,1440)
    # Mandatory explicit dated context; analyzer allows an implicit date but daily review does not.
    c=src.get("context") or {};wb=review_context(c,today)
    a=analyze(src)
    metrics={k:{"calendar_complete":a["windows"][k]["calendar_complete"],"complete_duration_s":a["windows"][k]["complete_duration_s"],"loads":a["windows"][k]["loads"]} for k in ("last_7","previous_7")}
    rec=recovery_state(store,uid,today,r["recovery_mode"],x["recovery_review"],consented)
    prof=physiology({"analysis_input":src,"physiology_request":x["physiology_request"]})
    _,concerns=quality(prof)
    flags=[];block=[];notes=[]
    past={k:s for k,s in ss.items() if s["date"]<str(today)}
    current=[s for s in ss.values() if s["date"]==str(today)]
    future=[s for s in ss.values() if s["date"]>str(today)]
    rows={v["id"]:v for v in a["activities"] if str(start)<=v["date"]<str(today)}
    linked=set();outcomes={}
    for q in arr(r["session_outcomes"],"outcomes"):
        q=exact(q,"session_id status activity_ids","outcome");sid=ident(q["session_id"])
        if sid not in past or sid in outcomes:raise InputError("unknown/repeated or not past session")
        status=q["status"]
        if status not in ("completed","partial","skipped","unknown"):raise InputError("bad outcome")
        ids=[ident(v) for v in arr(q["activity_ids"],"activity_ids")]
        if len(set(ids))!=len(ids) or set(ids)&linked or not set(ids)<=set(rows):raise InputError("invalid activity linkage")
        if (status in ("completed","partial"))!=bool(ids) or any(rows[i]["date"]!=past[sid]["date"] for i in ids):raise InputError("outcome mismatch")
        outcomes[sid]=status;linked.update(ids)
    if len(outcomes)!=len(past) or "unknown" in outcomes.values():block.append("past_session_outcomes_unresolved")
    if any(v in ("partial","skipped") for v in outcomes.values()):
        notes.append("missed_sessions_not_reallocated")
        if not r["missed_reviewed"]:block.append("missed_sessions_require_review")
    if set(rows)-linked and not r["unlinked_reviewed"]:block.append("unplanned_activity_requires_review")
    dayrows=[v for v in a["daily"] if str(start)<=v["date"]<str(today)]
    complete=all(v["status"] in ("complete","rest") for v in dayrows)
    used=ceil(fsum(v["duration_s"] for v in rows.values())/60) if complete else None
    reserved=sum(s["minutes"] for s in future)
    # All competition commitments later this week must be represented exactly in the approved plan.
    for e in ev:
        if start<=e["date"]<=start+timedelta(days=6):
            races=[s for s in ss.values() if s["date"]==str(e["date"]) and s["kind"]=="competition"]
            same=[v for v in ev if v["date"]==e["date"]]
            if any(v["estimated_minutes"] is None for v in same) or sum(s["minutes"] for s in races)!=sum(v["estimated_minutes"] or 0 for v in same):
                block.append("competition_commitment_requires_review")
    for s in ss.values():
        if s["kind"]=="competition" and not any(str(e["date"])==s["date"] for e in ev):block.append("competition_missing_from_calendar")
    gaps=[(e["date"]-today).days for e in ev]
    near=any(-1<=g<=1 for g in gaps)
    taper=any(-7<=g<0 or 0<g<=7 or (0<g<=21 and e["priority"]=="A") for g,e in zip(gaps,ev))
    if taper and not r["event_reviewed"]:block.append("event_phase_review_required")
    remaining=None if weekly is None or used is None else max(0,min(weekly,p["weekly_cap_minutes"])-used-reserved)
    if not complete or not all(v["calendar_complete"] for v in metrics.values()):block.append("recent_calendar_incomplete")
    for key in ("calendar_reviewed","other_load_reviewed","subjective_reviewed","performance_reviewed","equipment_reviewed"):
        if not r[key]:block.append(key+"_required")
    if a["profile"] is None:block.append("athlete_profile_missing")
    if not wb["date_is_current"] or wb["symptoms"]!="none":block.append("symptoms_or_current_context_unresolved")
    if len(wb["wellbeing"])!=4:block.append("wellbeing_incomplete")
    elif min(wb["wellbeing"].values())<=2:flags.append("low_subjective_wellbeing")
    if r["load_status"]=="unknown":block.append("load_review_missing")
    elif r["load_status"]=="fatigue_review":flags.append("load_fatigue_requires_review")
    if concerns:flags.append("comparable_performance_change_requires_review")
    flags+=rec["warnings"]
    if r["recovery_mode"]=="garmin":block+=rec["unknown"]
    if available is None or remaining is None:block.append("availability_or_weekly_budget_unknown")
    if len(current)>1:block.append("multiple_today_sessions_require_joint_review")
    if r["today_state"]=="unknown":block.append("today_activity_state_unknown")
    if r["recovery_mode"]=="manual" and any(v["kind"] not in EASY for v in current ) and not (approval["source_status"]=="accepted_scientific_mixed_draft" and len(current)==1 and current[0]["kind"]=="hard" and reduction is not None and reduction<current[0]["minutes"]):block.append("manual_recovery_not_sufficient_for_hard_session")
    proposal=None;action="hold_for_review"
    # Priority: no candidate when symptomatic, training already done, rest or race buffer.
    if "symptoms_or_current_context_unresolved" in block:action="hold_for_safety_review"
    elif r["today_state"]=="already_trained":action="already_trained_no_extra"
    elif near or any(s["kind"]=="competition" for s in current):action="competition_review_no_additional_training"
    elif not current or available==0:action="preserve_rest_or_unavailable"
    elif block:action="hold_for_review"
    elif flags:action="review_recovery_or_rest"
    else:
        s=current[0];cap=min(s["minutes"],available,remaining)
        if reduction is not None:cap=min(cap,reduction)
        if cap<20:action="review_cancel_session"
        elif cap==s["minutes"]:
            action="maintain_existing_for_review"
            proposal={"session_id":s["id"],"workout_fingerprint":s["workout_fingerprint"],"minutes_cap":cap,"kind":s["kind"],"requires_workout_rebuild":False}
        else:
            action="shorten_easy_for_review" if s["kind"] in EASY else "replace_hard_with_recovery_for_review"
            proposal={"session_id":s["id"],"workout_fingerprint":s["workout_fingerprint"],"minutes_cap":cap,"kind":s["kind"] if s["kind"] in EASY else "recovery","requires_workout_rebuild":True}
    out={"version":VERSION,"date":str(today),"plan_id":p["id"],"plan_revision":p["revision"],"plan_fingerprint":digest(p),
         "action":action,"proposal":proposal,"blockers":sorted(set(block)),"review_flags":sorted(set(flags)),"notes":notes,
         "budget":{"approved_weekly_cap":p["weekly_cap_minutes"],"actual_elapsed_week_minutes":used,"reserved_future_minutes":reserved,"remaining_today_minutes":remaining,"available_today_minutes":available},
         "load_windows":metrics,"recovery":rec,"subjective_context":wb,"performance_concerns":concerns,
         "event_review":{"nearest_upcoming_days":min((g for g in gaps if g>=0),default=None),"competition_buffer":near,"taper_or_return_review":taper},
         "automatic_save":False,"automatic_progression":False,"prescription_enabled":False,"requires_human_review":True,"physiological_validation":False,
         "source_ids":["P20-LOAD","P20-TAPER","P18-HRV"],"no_rescheduling_or_makeup":True}
    out["review_fingerprint"]=digest({"input":x,"output":out})
    return out
