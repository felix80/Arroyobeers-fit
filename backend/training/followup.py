"""Private closed-day follow-up. Never modifies workouts or uses outcomes to prescribe."""
from collections import Counter
from datetime import timedelta
from math import isfinite
from django.core import signing
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from cycling_engine import InputError
from .adaptive_coach import _archive_digest
from .daily_acceptance import effective_plan
from .daily_adaptation import WORKOUT_FIELDS, workout_hash
from .models import Activity, ActivitySeries, ScientificPlanBaseline, ScientificLearningConsent, Workout, Wellbeing
from .workout_fit import validate_steps

SALT = "cycling-step-review-v1"
DAYS = 28
MAX_SESSIONS = 200
VERSION = 1


def valid_number(v, low, high):
    return type(v) in (int, float) and isfinite(v) and low <= v <= high


def references(user, today):
    """Only unsuperseded, intact prospective references; cancellations stay visible."""
    start = today - timedelta(days=DAYS)
    rows = ScientificPlanBaseline.objects.filter(user=user, superseded_at__isnull=True,
        week_start__gte=start-timedelta(days=6), week_start__lt=today)
    result, unavailable = {}, 0
    for b in rows:
        try:
            if b.captured_on >= b.week_start or b.content_digest != _archive_digest(
                    user.pk, b.week_start, b.captured_on, b.content):
                raise ValueError("baseline")
            original = b.content["sessions"]
            if not isinstance(original, list) or not 1 <= len(original) <= 100:
                raise ValueError("sessions")
            effective = {}
            has_steps = bool(b.content.get("daily_plan"))
            if has_steps:
                p, _ = effective_plan(b, today)
                effective = {int(r["id"]): r for r in p["sessions"]}
            staged = {}
            for r in original:
                from datetime import date
                d = date.fromisoformat(r["date"])
                ident = int(r["id"])
                if not b.week_start <= d <= b.week_start+timedelta(days=6) or not valid_number(r["minutes"],1,1440):
                    raise ValueError("invalid row")
                if not start <= d < today:
                    continue
                if ident in result or ident in staged:
                    raise ValueError("duplicate reference")
                e = effective.get(ident)
                if e and e["date"] != r["date"]:
                    raise ValueError("amendment date")
                staged[ident] = {"id":ident,"date":d,"title":r["title"],"original_minutes":r["minutes"],
                    "effective_minutes":e["minutes"] if e else (0 if has_steps else r["minutes"]),
                    "fingerprint":e["workout_fingerprint"] if e else None,
                    "cancelled":has_steps and e is None,"baseline_digest":b.content_digest}
            result.update(staged)
        except (InputError, ValueError, TypeError, KeyError, AttributeError, OverflowError, ValidationError):
            unavailable += 1
    if len(result) > MAX_SESSIONS:
        raise InputError("Too many calendar sessions")
    return result, unavailable


def _ticket(w, r):
    return signing.dumps({"uid":w.user_id,"id":w.pk,"plan":r["baseline_digest"],
        "fingerprint":r["fingerprint"],"activity":w.linked_activity_id,
        "digest":w.linked_activity.file_digest},salt=SALT)


def report(user, today, *, include_tickets=True):
    start=today-timedelta(days=DAYS)
    refs, bad=references(user,today)
    # Include referenced workouts moved to another date so they cannot appear missing.
    live=list(Workout.objects.filter(user=user,date__range=(start,today-timedelta(days=1))).select_related("linked_activity")[:MAX_SESSIONS+1])
    if len(live)>MAX_SESSIONS:
        raise InputError("Too many calendar sessions")
    by_id={w.pk:w for w in live}
    by_id.update({w.pk:w for w in Workout.objects.filter(user=user,pk__in=set(refs)-set(by_id)).select_related("linked_activity")})
    activities=Activity.objects.filter(user=user,date__gte=start,date__lt=today).exclude(source="demo")
    active_ids=set(activities.values_list("pk",flat=True)[:10001])
    if len(active_ids)>10000:raise InputError("Too many activities")
    archived=set(ActivitySeries.objects.filter(activity_id__in=active_ids,activity__user=user).values_list("activity_id",flat=True))
    counts=Counter()
    covered=set()
    rows=[]
    for ident,r in sorted(refs.items(), key=lambda x:(x[1]["date"],x[0]),reverse=True):
        w=by_id.get(ident)
        a=w.linked_activity if w else None
        linked=bool(a and a.pk in active_ids and a.user_id==user.pk and a.date==r["date"])
        row={"id":ident,"date":str(r["date"]),"title":r["title"],"original_minutes":r["original_minutes"],
             "effective_minutes":r["effective_minutes"],"reported_minutes":None,"linked_timer_minutes":None,
             "rpe":None,"srpe_reported":None,"duration_difference_minutes":None,"step_review_available":False}
        if r["cancelled"]:
            status="cancelled_by_review" if w is None else "calendar_changed"
        elif not w:
            status="missing_calendar_row"
        elif w.date!=r["date"] or w.minutes!=r["effective_minutes"] or (
            r["fingerprint"] and workout_hash({k:getattr(w,k) for k in WORKOUT_FIELDS})!=r["fingerprint"]):
            status="calendar_changed"
        elif not r["fingerprint"]:
            status="duration_reference_only"
        elif w.completed and linked:
            status="marked_completed_linked"
        elif linked:
            status="linked_not_marked_completed"
        elif w.completed:
            status="marked_completed_unlinked"
        else:
            status="outcome_unknown"
        usable=status not in ("calendar_changed","missing_calendar_row","cancelled_by_review")
        if linked and usable:
            covered.add(a.pk)
            if valid_number(a.duration_seconds,1,86400):
                row["linked_timer_minutes"]=round(a.duration_seconds/60,2)
            if status=="marked_completed_linked" and r["fingerprint"] and a.pk in archived and a.file_digest and w.steps:
                row["step_review_available"]=True
                if include_tickets:row["step_ticket"]=_ticket(w,r)
        if w and usable:
            if valid_number(w.actual_minutes,1,1440):
                row["reported_minutes"]=w.actual_minutes
            if valid_number(w.rpe,0,10):
                row["rpe"]=w.rpe
            if w.completed and row["reported_minutes"] is not None and row["rpe"] is not None:
                row["srpe_reported"]=row["reported_minutes"]*row["rpe"]
                counts["reported_srpe_sessions"]+=1
            if row["linked_timer_minutes"] is not None:
                row["duration_difference_minutes"]=round(row["linked_timer_minutes"]-r["effective_minutes"],2)
        row["status"]=status
        counts[status]+=1
        counts["linked_timer_available"]+=row["linked_timer_minutes"] is not None
        counts["step_review_candidates"]+=row["step_review_available"]
        rows.append(row)
    # Coverage, not causal response estimates or a fitness score.
    wb=list(Wellbeing.objects.filter(user=user,date__gte=start,date__lt=today).values("date","sleep","legs","stress","motivation"))
    dates={r["date"] for r in wb if any(r[k] is not None for k in ("sleep","legs","stress","motivation"))}
    counts["other_calendar_rows"]=sum(w.pk not in refs for w in live)
    counts["activities_not_matched_to_reference"]=len(active_ids-covered)
    return {"mode":"training_followup","status":"descriptive_only","version":VERSION,
            "days":DAYS,"start":str(start),"end":str(today-timedelta(days=1)),
            "reference_sessions":len(rows),"invalid_references":bad,"counts":dict(counts),
            "rows":rows,"subjective_days":len(dates),"recorded_activity_rows":len(active_ids),
            "learning_enabled":settings.SCIENTIFIC_LEARNING_ENABLED,
            "learning_consent_row_present":ScientificLearningConsent.objects.filter(user=user).exists(),
            "interval_compliance_confirmed":False,"calendar_verified":False,
            "physiological_effect_estimated":False,"stagnation_estimated":False,
            "automatic_training_decision":False,"workouts_modified":False}


def compare_steps(steps, series, day):
    """One exact lap per planned step, with explicit human correspondence review.
    No duration-matching heuristics or alignment across pauses. Boundaries excluded.
    """
    from .archived_timing import inspect_timing
    t=inspect_timing(series)
    if (t["quality"]!="qualified_observed_windows" or not t["cached_grid_agrees"]
        or not t["local_date_agrees"] or t["cross_local_date"] or series["local_date"]!=str(day)
        or t["lap_status"]!="summary_agreement" or not series["timer_verified"]):
        return {"status":"timing_not_qualified","steps":[]}
    laps=series["summary_timing_evidence"]["laps"]
    spans=series["timer_intervals"]
    start=series["start_utc_s"]
    duration=sum(s["seconds"] for s in steps)
    if (len(laps)!=len(steps) or len(spans)!=1 or spans[0]["start_utc_s"]!=start
        or spans[0]["end_utc_s"]!=start+duration or series["timer_seconds"]!=duration
        or series["elapsed_seconds"]!=duration):
        return {"status":"lap_mapping_unavailable","steps":[]}
    result=[]
    cursor=start
    records=series["records"]
    from bisect import bisect_left
    times=[r["timestamp_utc_s"] for r in records]
    for i,(step,lap) in enumerate(zip(steps,laps),1):
        n=step["seconds"]
        if (lap.get("start_time")!=cursor or lap.get("total_timer_time")!=n or lap.get("total_elapsed_time")!=n):
            return {"status":"lap_mapping_unavailable","steps":[]}
        lo,hi=cursor+1,cursor+n-1
        cursor+=n
        denom=max(0,hi-lo)
        channel={"power":"power_w","heart_rate":"hr_bpm"}.get(step["target"])
        vals=[] if not channel or not denom else [
            r[channel] for r in records[bisect_left(times,lo):bisect_left(times,hi)]
            if valid_number(r.get(channel),0 if channel=="power_w" else 1,2000 if channel=="power_w" else 250)]
        within=sum((step["low"]<=v<=step["high"] if channel=="power_w" else v<=step["high"]) for v in vals)
        result.append({"step":i,"intensity":step["intensity"],"target":step["target"],
             "planned_seconds":n,"reviewable_interior_seconds":denom,"observed_seconds":len(vals) if channel else None,
             "within_observed_seconds":within if vals else None,
             "observed_in_target_pct":round(100*within/len(vals),1) if vals else None,
             "coverage_pct":round(100*len(vals)/denom,1) if denom and channel else None})
    return {"status":"owner_reviewed_lap_comparison","steps":result}


def review_steps(user,today,body):
    if set(body)!={"action","ticket","laps_reviewed","device_context_reviewed"} or body["laps_reviewed"] is not True or body["device_context_reviewed"] is not True:
        raise InputError("Explicit mapping and device review required")
    ticket=body["ticket"]
    if not isinstance(ticket,str) or len(ticket)>2048:raise InputError("Invalid ticket")
    try:signed=signing.loads(ticket,salt=SALT,max_age=900)
    except signing.BadSignature:raise InputError("Expired ticket") from None
    if not isinstance(signed,dict) or signed.get("uid")!=user.pk or type(signed.get("id")) is not int:raise InputError("Foreign ticket")
    refs,_=references(user,today)
    r=refs.get(signed.get("id"))
    w=Workout.objects.filter(user=user,pk=signed.get("id"),completed=True).select_related("linked_activity").first()
    if (not r or not w or r["cancelled"] or not r["fingerprint"] or w.date!=r["date"]
        or workout_hash({k:getattr(w,k) for k in WORKOUT_FIELDS})!=r["fingerprint"]
        or signed.get("plan")!=r["baseline_digest"] or signed.get("fingerprint")!=r["fingerprint"]
        or not w.linked_activity or w.linked_activity_id!=signed.get("activity")
        or w.linked_activity.user_id!=user.pk or w.linked_activity.date!=w.date
        or w.linked_activity.source=="demo" or not w.linked_activity.file_digest
        or signed.get("digest")!=w.linked_activity.file_digest):
        raise InputError("Changed workout or link")
    from .activity_series import load_key, read_series
    try:
        steps=validate_steps(w.steps,w.minutes,allow_empty=False)
        archive=read_series(user.pk,w.linked_activity_id,load_key(create=False))
        comparison=compare_steps(steps,archive["series"],w.date) if archive else {"status":"archive_unavailable","steps":[]}
    except (OSError,ValueError,TypeError,KeyError,InputError,ValidationError):
        comparison={"status":"archive_or_steps_unavailable","steps":[]}
    return {"mode":"training_step_followup",**comparison,"title":w.title,"date":str(w.date),
            "mapping_owner_reported":True,"sample_source_confirmed":False,"physiological_validation":False,
            "automatic_training_decision":False,"learning_update":False,"workouts_modified":False}
