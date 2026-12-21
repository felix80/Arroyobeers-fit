"""Private in-memory history review. No raw records, device IDs or decisions."""
from collections import Counter
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from secrets import token_bytes
from zoneinfo import ZoneInfo
from cycling_engine.metrics import InputError,number,iso_date
from cycling_longitudinal.pilot import dates90,collect_activity_files
from garmin_ingest import decode
from garmin_ingest.store import owner
from garmin_recovery.metadata import extract_fit_metadata
from cycling_observed.observed import inspect_activity,candidates
from cycling_field_validation.field import reference_samples
VERSION="0.23.0"
FIELDS=("configured_ftp_w","session_threshold_power_w","configured_hrmax_bpm","profile_biking_hrmax_bpm","configured_threshold_hr_bpm")

def resolve(c,keys):
    fields=[c.get(k,{"status":"missing","value":None}) for k in keys]
    if any(f["status"]=="conflicting" for f in fields):return None,"conflicting_field"
    vs=[f["value"] for f in fields if f["status"]=="recorded_candidate" and f["value"] is not None]
    if not vs:return None,"missing"
    if len(set(vs))>1:return None,"conflicting_sources"
    return vs[0],"agreeing_candidates" if len(vs)>1 else "single_candidate"

def chronology(rows,key,dates=False):
    """Collapse consecutive observed configurations only; missing/conflict breaks continuity."""
    blocks=[]
    for r in rows:
        val,status=r[key]
        if blocks and blocks[-1]["value"]==val:
            b=blocks[-1];b["activities"]+=1;b["statuses"][status]+=1
            if dates:b["last_observed_date"]=r["date"]
        else:
            b={"value":val,"activities":1,"statuses":Counter({status:1})}
            if dates:b.update(first_observed_date=r["date"],last_observed_date=r["date"])
            blocks.append(b)
    changes=sum(a["value"] is not None and b["value"] is not None and a["value"]!=b["value"] for a,b in zip(blocks,blocks[1:]))
    return {"observed_blocks":blocks,"adjacent_value_changes":changes,
            "not_effective_date_or_continuous_calibration":True}

def sensor_summary(rows,k):
    unique=set();last=None;changes=0;comparable=0;status=Counter();runs=Counter()
    for r in rows:
        s=r["sensors"].get(k,{})
        state=s.get("status","metadata_unavailable");status[state]+=1
        ids=s.get("candidates",[]);unique.update(ids)
        cur=ids[0] if state=="single_candidate" and len(ids)==1 else None
        if cur is not None:
            runs[cur]+=1
            if last is not None:
                comparable+=1;changes+=cur!=last
        last=cur # unknown breaks comparison
    return {"statuses":dict(status),"distinct_candidate_count":len(unique),
            "single_candidate_activity_counts_sorted":sorted(runs.values(),reverse=True),
            "adjacent_comparable_pairs":comparable,"adjacent_candidate_changes":changes,
            "not_sensor_attribution":True}

def discrepancy_bucket(v):
    if v is None:return "unavailable"
    if abs(v)<=.001:return "within_1ms"
    sign="positive" if v>0 else "negative"
    a=abs(v);size="up_to_1s" if a<=1 else "1_to_5s" if a<=5 else "5_to_30s" if a<=30 else "30_to_120s" if a<=120 else "over_120s"
    return sign+"_"+size

def timing_detail(s,r):
    _,top,paired,_=candidates(s)
    last=s["timer_events"][-1]["timestamp_utc_s"] if s["timer_events"] else None
    diff=None if last is None else last-(s["start_utc_s"]+s["elapsed_seconds"])
    return {"topology":top,"last_event_vs_session_end":discrepancy_bucket(diff),
            "paired_timer_vs_summary":discrepancy_bucket(None if paired is None else paired-s["timer_seconds"]),
            "lap_status":r["lap_check"]["status"]}

def run(raws,as_of,zone,ftp,hrmax,*,uid=1,include_config_timeline=False):
    ftp=number(ftp,"FTP reference",minimum=1,maximum=3000);hrmax=number(hrmax,"HRmax reference",minimum=1,maximum=300)
    uid=owner(uid);ds=set(dates90(as_of));tz=ZoneInfo(zone)
    if type(include_config_timeline) is not bool:raise InputError("invalid timeline flag")
    seen=set();starts=Counter();invalid_days=set();rows=[];counts=Counter();quality=Counter();grid=Counter();issues=Counter();details={k:Counter() for k in ("topology","last_event_vs_session_end","paired_timer_vs_summary","lap_status")}
    pseudokey=token_bytes(32);budget=0
    for raw in raws:
        counts["received"]+=1
        if counts["received"]>300:raise InputError("activity limit")
        if not isinstance(raw,bytes):counts["rejected"]+=1;continue
        dig=sha256(raw).digest()
        if dig in seen:counts["duplicates"]+=1;continue
        seen.add(dig)
        try:s=decode(raw,zone)
        except (InputError,ValueError,TypeError):counts["rejected"]+=1;continue
        counts["decoded"]+=1
        budget+=len(s["records"])+int(s["elapsed_seconds"])
        if budget>2_000_000:raise InputError("sample budget exceeded")
        d=s["local_date"]
        if d not in ds:counts["outside_window"]+=1;continue
        end=datetime.fromtimestamp(s["start_utc_s"]+s["elapsed_seconds"]-.001,timezone.utc).astimezone(tz).date()
        if str(end)!=d:
            counts["cross_boundary"]+=1;day=iso_date(d,"day")
            while day<=end:
                if str(day) in ds:invalid_days.add(str(day))
                day+=timedelta(days=1)
            continue
        start=s["start_utc_s"];starts[start]+=1;counts["within_window"]+=1
        r=inspect_activity(s);quality[r["quality"]]+=1;grid[r["grid_status"]]+=1
        qualified=r["quality"]=="qualified_observed_windows"
        if not qualified:
            invalid_days.add(d);counts["timing_review"]+=1;issues.update(r["grid_issues"])
            for k,v in timing_detail(s,r).items():details[k][v]+=1
        try:m=extract_fit_metadata(raw,uid,pseudokey)
        except (InputError,ValueError,TypeError):
            counts["metadata_failures"]+=1;m={"recorded_config":{},"device_candidates":{}}
        c=m["recorded_config"]
        p=resolve(c,("configured_ftp_w","session_threshold_power_w"))
        h=resolve(c,("configured_hrmax_bpm","profile_biking_hrmax_bpm"))
        row={"start":start,"date":d,"ftp":p,"hrmax":h,"fields":c,"sensors":m["device_candidates"],"qualified":qualified}
        if qualified:
            fixed=reference_samples(s,ftp,hrmax)
            # If one candidate is absent, discard its counter; never use the substituted reference as history.
            historic=reference_samples(s,p[0] if p[0] is not None else ftp,h[0] if h[0] is not None else hrmax)
            row["scenarios"]={"fixed":fixed,"historic":historic}
        rows.append(row)
    for r in rows:
        if starts[r["start"]]>1:invalid_days.add(r["date"])
    counts["same_start_conflicting_files"]=sum(n for n in starts.values() if n>1)
    ordered=sorted((r for r in rows if starts[r["start"]]==1),key=lambda r:r["start"])
    field_values={k:Counter() for k in FIELDS};field_status={k:Counter() for k in FIELDS}
    for r in ordered:
        for k in FIELDS:
            f=r["fields"].get(k,{"status":"missing","value":None});field_status[k][f["status"]]+=1
            if f["status"]=="recorded_candidate" and f["value"] is not None:field_values[k][f["value"]]+=1
    def numeric(c):return [{"value":v,"activities":n} for v,n in sorted(c.items())]
    config={}
    for k in ("ftp","hrmax"):
        hist=Counter(r[k][0] for r in ordered if r[k][0] is not None)
        config[k]={"values":numeric(hist),"resolution_statuses":dict(Counter(r[k][1] for r in ordered)),
                   **chronology(ordered,k,include_config_timeline)}
    comparisons={}
    for channel,key,sensor_key in (("power","ftp","power"),("pulse","hrmax","hr")):
        ref=Counter();hist=Counter();with_sensor=Counter();n=0;missing=0
        for r in ordered:
            if not r["qualified"] or r["date"] in invalid_days:continue
            if r[key][0] is None:missing+=1;continue
            aa=r["scenarios"]["fixed"][channel];bb=r["scenarios"]["historic"][channel]
            if sum(aa.values())!=sum(bb.values()):raise InputError("scenario denominator mismatch")
            if not aa:continue
            ref.update(aa);hist.update(bb);n+=1
            if r["sensors"].get(sensor_key,{}).get("status")=="single_candidate":with_sensor.update(bb)
        comparisons[channel]={"activities":n,"qualified_activities_missing_or_conflicting_calibration":missing,
                              "same_observed_samples":sum(ref.values()),"fixed_reference_samples":dict(ref),
                              "recorded_candidate_samples":dict(hist),"single_sensor_candidate_subset_samples":dict(with_sensor),
                              "not_historical_calibration_confirmation":True}
    return {"version":VERSION,"reference":{"ftp_w":ftp,"hrmax_bpm":hrmax},"activity_counts":dict(counts),
            "recorded_fields":{k:{"values":numeric(field_values[k]),"statuses":dict(field_status[k])} for k in FIELDS},
            "configuration_history":config,"sensor_audit":{k:sensor_summary(ordered,k) for k in ("power","hr")},
            "timing_audit":{"grid_statuses":dict(grid),"quality_counts":dict(quality),"issue_counts":dict(issues),
                            "reviewed_file_details":{k:dict(v) for k,v in details.items()},"excluded_days":len(invalid_days),"no_repair_applied":True},
            "matched_sample_scenarios":comparisons,"historical_calibration_confirmed":False,"thresholds_measured":False,
            "verified_calendar_days":0,"physiological_validation":False,"automatic_training_decision":False,
            "learning_update":False,"private_activity_rows_exported":False,"config_dates_exported":include_config_timeline}

def run_live(client,uid,client_uid,as_of,zone,ftp,hrmax,*,consented=False,include_config_timeline=False):
    if owner(uid)!=owner(client_uid) or consented is not True:raise InputError("owner and consent required")
    raws,enum=collect_activity_files(client,uid,client_uid,as_of,consented=True)
    r=run(raws,as_of,zone,ftp,hrmax,uid=uid,include_config_timeline=include_config_timeline)
    r["activity_enumeration"]=enum
    return r
