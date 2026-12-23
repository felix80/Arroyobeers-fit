"""Conservative reconciliation of fractional FIT summary and integer timestamp grid.
Does not certify timer equality, interpolate samples or recover missing timer events.
"""
from bisect import bisect_right
from math import ceil
STOP={1,4,8,9,"stop","stop_all","stop_disable","stop_disable_all"}
STOP_ALL={4,"stop_all"}
START={0,"start"}

def reconcile(series):
    start=series["start_utc_s"];elapsed=series["elapsed_seconds"];timer=series["timer_seconds"]
    end=start+elapsed;events=series["timer_events"];records=series["records"]
    failures=[];notes=[];spans=[];open_at=None;prev=None;last_kind=None;redundant=0
    exact=series["timer_verified"]
    for e in events:
        t=e["timestamp_utc_s"];k=e["kind"]
        if t<start or (prev is not None and t<prev):
            failures.append("unordered_or_pre_session_timer_event");break
        prev=t
        if k in START:
            if open_at is not None or t>end+2:
                failures.append("double_or_outside_start");break
            open_at=t
        elif k in STOP:
            if open_at is None:
                # Duplicate STOP_ALL is state-preserving; never invent a start.
                if k in STOP_ALL and last_kind in STOP_ALL and spans:
                    redundant+=1
                else:
                    failures.append("unpaired_stop");break
            else:
                if t<=open_at or t>end+2:
                    failures.append("invalid_or_outside_stop");break
                spans.append((open_at,t));open_at=None
        else:
            failures.append("unknown_timer_event");break
        last_kind=k
    if open_at is not None:failures.append("unclosed_timer")
    if not spans or spans[0][0]!=start:failures.append("missing_initial_start")
    duration=sum(b-a for a,b in spans);delta=duration-timer
    # Deliberately conservative engineering limit for observed quantization,
    # not a Garmin guarantee and not valid for an exactly integral summary.
    budget=min(5,max(1,len(spans))) 
    if abs(delta)>budget+1e-8:failures.append("grid_summary_discrepancy")
    if not exact and elapsed==int(elapsed) and timer==int(timer):
        failures.append("integral_summary_not_exact")
    outside=sum(r["timestamp_utc_s"]<start or r["timestamp_utc_s"]>ceil(end)+1 for r in records)
    if outside:failures.append("record_outside_summary_tolerance")
    if not records:failures.append("no_records")
    starts=[a for a,b in spans];ends={b for a,b in spans}
    paused=0
    for r in records:
        t=r["timestamp_utc_s"];i=bisect_right(starts,t)-1
        if i>=0 and t<spans[i][1]:continue
        if t in ends:continue
        # A sample exactly one second beyond an event endpoint can reflect timestamp resolution.
        if i>=0 and t==spans[i][1]+1:continue
        paused+=1
    if paused:failures.append("samples_in_nonactive_interior")
    if redundant:notes.append("redundant_stop_all_ignored_without_adding_active_time")
    if not exact:notes.append("summary_and_event_quantization_not_exact")
    if exact and not failures:status="exact"
    elif not failures:status="reconciled_integer_grid"
    else:status="review_required"
    return {"status":status,"grid_seconds":duration,"reported_timer_seconds":timer,
        "grid_minus_reported_s":round(delta,3),"allowed_discrepancy_s":budget,
        "redundant_stop_all":redundant,"nonactive_interior_records":paused,
        "issues":sorted(set(failures)),"notes":notes,
        "intervals":[{"start_utc_s":a,"end_utc_s":b} for a,b in spans] if status!="review_required" else [],
        "not_exact_timer_certification":status!="exact"}
