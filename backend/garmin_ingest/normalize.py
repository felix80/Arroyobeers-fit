"""Extract and preserve UTC records and separate timer runs, no GPS or invented channels."""
from datetime import datetime,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from hashlib import sha256
from cycling_engine.metrics import InputError,number
from .fit_reader import iter_subset,iter_fitdecode,FitRejected
from .timing import reconcile
def int_timestamp(v):
    if type(v) is not int or not 631065600<=v<=4102444800:raise FitRejected("invalid UTC timestamp")
    return v
def decode(raw,zone_name,*,decoder="fitdecode"):
    try:zone=ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError,TypeError,ValueError) as e:raise FitRejected("IANA timezone required") from e
    if decoder not in ("fitdecode","subset"):raise FitRejected("unknown decoder")
    messages=iter_fitdecode(raw) if decoder=="fitdecode" else iter_subset(raw)
    files=[];sessions=[];laps=[];records=[];events=[]
    for name,val in messages:
        if name=="file_id":files.append(val)
        elif name=="session":sessions.append(val)
        elif name=="lap":
            laps.append(val)
            if len(laps)>10000:raise FitRejected("lap limit")
        elif name=="record":
            t=int_timestamp(val.get("timestamp"))
            if records and t<=records[-1]["timestamp_utc_s"]:raise FitRejected("duplicate/unordered record timestamp")
            r={"timestamp_utc_s":t}
            for f,k,upper in (("power","power_w",3000),("heart_rate","hr_bpm",300),("cadence","cadence_rpm",300)):
                if f in val:
                    n=number(val[f],f,maximum=upper)
                    r[k]=None if f=="heart_rate" and n==0 else n
            records.append(r)
            if len(records)>604800:raise FitRejected("record limit")
        elif name=="event" and val.get("event") in (0,"timer"):
            t=int_timestamp(val.get("timestamp"));kind=val.get("event_type")
            events.append((t,kind))
            if len(events)>10000:raise FitRejected("event limit")
    if len(files)!=1 or files[0].get("type") not in (4,"activity") or len(sessions)!=1 or sessions[0].get("sport") not in (2,"cycling"):
        raise FitRejected("only single cycling activity FIT")
    s=sessions[0];start=int_timestamp(s.get("start_time"))
    elapsed=number(s.get("total_elapsed_time"),"elapsed",minimum=1,maximum=604800)
    timer=number(s.get("total_timer_time"),"timer",minimum=1,maximum=elapsed)
    end=start+elapsed
    blocks=[];spans=[];open_at=None;prev=None
    for t,kind in events:
        if t<start or t>end or (prev is not None and t<prev):blocks.append("timer_event_outside_or_unordered");break
        prev=t
        if kind in (0,"start"):
            if open_at is not None:blocks.append("timer_double_start");break
            open_at=t
        elif kind in (1,4,8,9,"stop","stop_all","stop_disable","stop_disable_all"):
            if open_at is None or t<=open_at:blocks.append("timer_stop_without_start");break
            spans.append((open_at,t));open_at=None
        else:blocks.append("unknown_timer_event");break
    if open_at is not None:blocks.append("unclosed_timer_run")
    if not spans:blocks.append("no_verified_timer_runs")
    if sum(b-a for a,b in spans)!=timer:blocks.append("timer_duration_mismatch")
    if any(r["timestamp_utc_s"]<start or r["timestamp_utc_s"]>end for r in records):blocks.append("record_outside_session")
    # Terminal and paused records remain stored, but not active seconds.
    segments=[];idx=0;paused=0
    for a,b in spans:
        while idx<len(records) and records[idx]["timestamp_utc_s"]<a:paused+=1;idx+=1
        left=idx
        while idx<len(records) and records[idx]["timestamp_utc_s"]<b:idx+=1
        rr=records[left:idx];segments.append({"start_utc_s":a,"end_utc_s":b,"record_count":len(rr),"missing_timestamps":b-a-len(rr),
            "power_samples":sum(r.get("power_w") is not None for r in rr),"hr_samples":sum(r.get("hr_bpm") is not None for r in rr)})
    paused+=len(records)-idx
    if not records:blocks.append("no_records")
    result={"schema":"fit-series-v1","fit_sha256":sha256(raw).hexdigest(),"decoder":decoder,"start_utc_s":start,
      "local_date":datetime.fromtimestamp(start,timezone.utc).astimezone(zone).date().isoformat(),"timezone":zone_name,
      "discipline":"indoor" if s.get("sub_sport") in (6,58,"indoor_cycling","virtual_activity") else "other",
      "elapsed_seconds":elapsed,"timer_seconds":timer,"records":records,"timer_intervals":segments,"timer_events":[{"timestamp_utc_s":t,"kind":k} for t,k in events],
      "timer_verified":not blocks,"issues":sorted(set(blocks)),"non_active_or_boundary_records":paused,
      "power_sensor_id":None,"hr_sensor_id":None,"sensor_attribution":"not_inferred_from_file_device_id"}
    result["device_summary"]={k:number(s[k],k,maximum=1e9) for k in ("avg_heart_rate","avg_cadence","avg_power","normalized_power","total_work") if k in s}
    result["summary_timing_evidence"]={"session_timestamp_utc_s":s.get("timestamp"),"first_lap_index":s.get("first_lap_index"),"num_laps":s.get("num_laps"),"laps":laps}
    result["timer_grid"]=reconcile(result)
    return result
def project(series,activity_id,*,power_source=None,hr_source=None,attribution_reviewed=False):
    """Produce single-run phase5 activity only; multiple runs stay intact, duration summary retained."""
    from cycling_engine.metrics import boolean
    if not isinstance(activity_id,str) or not activity_id.strip() or len(activity_id)>150:raise InputError("activity_id invalid")
    reviewed=boolean(attribution_reviewed,"attribution_reviewed")
    for v in (power_source,hr_source):
        if v is not None and (not isinstance(v,str) or not v.strip() or len(v)>150):raise InputError("invalid sensor id")
    timer=series["timer_seconds"]
    if timer!=int(timer):return {"status":"fractional_duration_not_projected","activity":None}
    a={"id":activity_id,"date":series["local_date"],"discipline":series["discipline"],"duration_s":int(timer)}
    spans=series["timer_intervals"]
    if not series["timer_verified"] or len(spans)!=1:return {"status":"summary_only_runs_not_flattened","activity":a}
    run=spans[0];start=run["start_utc_s"];end=run["end_utc_s"]
    for field,key,source in (("power_w","power_w_1hz",power_source),("hr_bpm","hr_bpm_1hz",hr_source)):
        if not reviewed or source is None:continue
        samples=[None]*(end-start)
        for r in series["records"]:
            t=r["timestamp_utc_s"]
            if start<=t<end:samples[t-start]=r.get(field)
        if any(v is not None for v in samples):
            a[key]=samples;a["power_source_id" if key=="power_w_1hz" else "hr_source_id"]=source
    if "power_w_1hz" in a or "hr_bpm_1hz" in a:
        a.update(sample_interval_s=1,time_basis="active_contiguous_1hz")
        return {"status":"single_run_with_attributed_channels","activity":a}
    return {"status":"summary_only_sensor_attribution_required","activity":a}

def project_runs(series,*,power_source=None,hr_source=None,attribution_reviewed=False):
    """Run-level views, not independent activities; never aggregate across pauses."""
    from cycling_engine.metrics import boolean
    reviewed=boolean(attribution_reviewed,"attribution_reviewed")
    for v in (power_source,hr_source):
        if v is not None and (not isinstance(v,str) or not v.strip() or len(v)>150):raise InputError("invalid sensor id")
    if not series["timer_verified"]:return {"status":"timer_review_required","runs":[]}
    runs=[];idx=0;records=series["records"]
    for span in series["timer_intervals"]:
        start,end=span["start_utc_s"],span["end_utc_s"];n=end-start
        while idx<len(records) and records[idx]["timestamp_utc_s"]<start:idx+=1
        left=idx
        while idx<len(records) and records[idx]["timestamp_utc_s"]<end:idx+=1
        view={"start_utc_s":start,"end_utc_s":end,"duration_s":n,"not_a_separate_activity":True}
        for field,key,source in (("power_w","power_w_1hz",power_source),("hr_bpm","hr_bpm_1hz",hr_source)):
            if not reviewed or source is None:continue
            vals=[None]*n
            for r in records[left:idx]:vals[r["timestamp_utc_s"]-start]=r.get(field)
            if any(v is not None for v in vals):
                view[key]=vals;view["power_source_id" if key=="power_w_1hz" else "hr_source_id"]=source
        runs.append(view)
    return {"status":"separate_verified_timer_runs","runs":runs}
