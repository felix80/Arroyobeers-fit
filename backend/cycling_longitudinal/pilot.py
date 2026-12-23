"""Non-prescriptive, owner-bound 90-day diagnostic; no persistence or raw output."""
from collections import Counter
from datetime import datetime, timezone, timedelta
from statistics import median
from math import fsum,sqrt
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo
from cycling_engine.metrics import InputError,iso_date,number,boolean
from garmin_ingest import decode
from garmin_ingest.fit_reader import MAX_FIT_BYTES
from garmin_ingest.store import owner
from garmin_ingest.sync import external_id
from garmin_recovery.wellness import fetch_recovery

def dates90(as_of):
    end=iso_date(as_of,"as_of")
    return [str(end-timedelta(days=i)) for i in range(90,0,-1)]

def collect_wellness(client,uid,client_uid,as_of,*,consented=False):
    if owner(uid)!=owner(client_uid) or consented is not True:raise InputError("owner and explicit consent required")
    dates=dates90(as_of);days={d:{} for d in dates};chunks=[];http_codes=[]
    for i in range(0,90,30):
        ds=dates[i:i+30]
        r=fetch_recovery(client,uid,client_uid,ds[0],ds[-1],as_of,consented=True)
        for day in ds:
            for stream,source in r["sources"].items():
                row=r["days"][day].get(stream)
                days[day][stream]=row if row is not None else {"status":source["status"],"metrics":None}
        chunks.append({s:v["status"] for s,v in r["sources"].items()})
        http_codes.append({s:v["http_status"] for s,v in r["sources"].items() if v.get("http_status") is not None})
    return {"days":days,"chunks":chunks,"chunk_http_statuses":http_codes,"schema_live_validated":False}

def read_files(paths):
    for p in paths:
        path=Path(p)
        if path.is_file() and path.stat().st_size<=MAX_FIT_BYTES:
            with path.open("rb") as f:yield f.read(MAX_FIT_BYTES+1)
        else:yield b""

def activity_days(raws,as_of,zone_name):
    dates=dates90(as_of);zone=ZoneInfo(zone_name)
    days={d:{"minutes":0., "count":0,"cross_boundary":False,"timing_review":False} for d in dates}
    counts=Counter();seen=set();starts=set()
    for raw in raws:
        counts["received"]+=1
        if counts["received"]>300:raise InputError("activity limit 300")
        if not isinstance(raw,bytes):counts["rejected"]+=1;continue
        dig=sha256(raw).digest()
        if dig in seen:counts["duplicates"]+=1;continue
        seen.add(dig)
        try:s=decode(raw,zone_name)
        except (InputError,ValueError,TypeError):counts["rejected"]+=1;continue
        counts["decoded"]+=1
        day=s["local_date"]
        if day not in days:counts["outside_window"]+=1;continue
        end=datetime.fromtimestamp(s["start_utc_s"]+s["elapsed_seconds"]-0.001,timezone.utc).astimezone(zone).date()
        if str(end)!=day:
            counts["cross_boundary"]+=1
            d=iso_date(day,"day")
            while d<=end:
                if str(d) in days:days[str(d)]["cross_boundary"]=True
                d+=timedelta(days=1)
            continue
        if s["start_utc_s"] in starts:
            counts["same_start_conflict"]+=1;days[day]["timing_review"]=True;continue
        starts.add(s["start_utc_s"])
        grid=s["timer_grid"]["status"]
        if grid not in ("exact","reconciled_integer_grid"):
            days[day]["timing_review"]=True;counts["timing_review"]+=1
        days[day]["minutes"]+=s["timer_seconds"]/60
        days[day]["count"]+=1
        counts["within_window"]+=1
    return {"days":days,"counts":dict(counts)}

def collect_activity_files(client,uid,client_uid,as_of,*,consented=False,max_pages=15):
    """Existing server search/download signatures. Yields raw bytes in memory, no files written."""
    if owner(uid)!=owner(client_uid) or consented is not True:raise InputError("owner and consent required")
    if type(max_pages) is not int or not 1<=max_pages<=15:raise InputError("invalid page limit")
    ds=dates90(as_of);start,end=iso_date(ds[0],"start"),iso_date(ds[-1],"end")
    state={"enumeration_complete":False,"pages":0,"ids_seen":0,"download_failures":0,"status":"partial"}
    def raws():
        ids=set();offset=0
        for _ in range(max_pages):
            try:page=client.search(start,end,offset,20)
            except Exception:state["reason"]="search_failed";return
            state["pages"]+=1
            if not isinstance(page,list) or len(page)>20 or any(not isinstance(r,dict) for r in page):
                state["reason"]="page_schema_review";return
            if not page:
                state["enumeration_complete"]=True
                state["status"]="enumeration_complete" if not state["download_failures"] else "partial"
                return
            try:new=[external_id(r.get("activityId")) for r in page]
            except InputError:state["reason"]="invalid_activity_id";return
            if len(new)!=len(set(new)) or set(new)&ids:state["reason"]="repeated_ids";return
            ids.update(new);state["ids_seen"]=len(ids)
            for i in new:
                try:raw=client.download(i)
                except Exception:state["download_failures"]+=1;continue
                if not isinstance(raw,bytes) or len(raw)>MAX_FIT_BYTES:
                    state["download_failures"]+=1;continue
                yield raw
            offset+=len(page)
        state["reason"]="page_limit"
    return raws(),state

CHANNELS={"sleep":("sleep_seconds",1,86400),"hrv":("overnight_hrv_ms",1,1000),"daily":("resting_hr_bpm",1,300)}
def metric(row,stream):
    if row.get("status")!="observed":return None
    m=row.get("metrics") or {}
    if stream=="sleep" and m.get("provider_window_confirmed") is False:return None
    k,lo,hi=CHANNELS[stream]
    try:return number(m.get(k),k,minimum=lo,maximum=hi)
    except InputError:return None

def rank(xs):
    order=sorted(range(len(xs)),key=lambda i:xs[i]);r=[0.]*len(xs);i=0
    while i<len(xs):
        j=i+1
        while j<len(xs) and xs[order[j]]==xs[order[i]]:j+=1
        for k in range(i,j):r[order[k]]=(i+1+j)/2
        i=j
    return r
def spearman(pairs):
    if len(pairs)<20:return None
    x,y=map(rank,zip(*pairs));mx=fsum(x)/len(x);my=fsum(y)/len(y)
    ax=[v-mx for v in x];ay=[v-my for v in y]
    den=sqrt(fsum(v*v for v in ax)*fsum(v*v for v in ay))
    return round(fsum(a*b for a,b in zip(ax,ay))/den,4) if den else None

def audit(as_of,activities,wellness=None,*,verified_days=(),context_reviewed=False,schema_reviewed=False,calendar_alignment_reviewed=False):
    """Report coverage only unless trusted reviews attest all required contexts.
    No unrecorded day assumed rest. Correlation is exploratory, not causal/predictive.
    """
    dates=dates90(as_of);ad=activities["days"]
    if set(ad)!=set(dates):raise InputError("activity calendar mismatch")
    if wellness is not None and set(wellness["days"])!=set(dates):raise InputError("wellness calendar mismatch")
    for flag in (context_reviewed,schema_reviewed,calendar_alignment_reviewed):boolean(flag,"review flag")
    verified=set(verified_days)
    if not verified<=set(dates):raise InputError("verified day outside window")
    counts=activities["counts"]
    # Rejected/duplicate downloads or out-of-window files prevent trusting a complete denominator.
    conflicts=any(counts.get(k,0) for k in ("rejected","same_start_conflict","outside_window","duplicates"))
    eligible={d for d in verified if not conflicts and not ad[d]["cross_boundary"] and not ad[d]["timing_review"]}
    wd=wellness["days"] if wellness is not None else {d:{} for d in dates}
    result={"requested_days":90,"activity_file_counts":counts,"days_with_recorded_cycling":sum(v["count"]>0 for v in ad.values()),
      "days_without_recorded_cycling_not_necessarily_rest":sum(v["count"]==0 for v in ad.values()),
      "observed_cycling_hours":round(fsum(v["minutes"] for v in ad.values())/60,3),
      "verified_eligible_days":len(eligible),"verified_zero_cycling_days":sum(ad[d]["count"]==0 for d in eligible),
      "channels":{},"comparisons":{},"no_causality_or_training_decision":True,"physiological_validation":False,
      "personal_data_rows_exported":False}
    reviewed=context_reviewed and schema_reviewed and calendar_alignment_reviewed
    for s in CHANNELS:
        vals={d:metric(wd[d].get(s,{}),s) for d in dates}
        result["channels"][s]={"usable_days":sum(v is not None for v in vals.values()),
           "status_counts":dict(Counter(wd[d].get(s,{}).get("status","not_queried") for d in dates)),
           "latest_closed_day_available":vals[dates[-1]] is not None}
        result["comparisons"][s]={}
        for lag in (1,7):
            pairs=[];observed_pairs=0
            for i,d in enumerate(dates):
                if i<lag or vals[d] is None:continue
                prior=dates[i-lag:i]
                if all(not ad[p]["cross_boundary"] and not ad[p]["timing_review"] for p in prior) and any(ad[p]["count"] for p in prior):
                    observed_pairs+=1
                if all(p in eligible for p in prior):pairs.append((fsum(ad[p]["minutes"] for p in prior),vals[d]))
            result["comparisons"][s][f"prior_{lag}_cycling_days"]={
               "candidate_observed_pairs_not_complete":observed_pairs,
               "verified_calendar_pairs":len(pairs),
               "spearman_exploratory":spearman(pairs) if reviewed else None,
               "reviewed_context":reviewed,
               "interpretation":"observed cycling duration vs later calendar-date metric; not intensity, causality or forecast"}
    if wellness is not None:
        result["wellness_chunk_statuses"]=wellness["chunks"]
        result["wellness_chunk_http_statuses"]=wellness.get("chunk_http_statuses",[])
    return result

def run_live(client,uid,client_uid,as_of,zone,*,consented=False):
    wellness=collect_wellness(client,uid,client_uid,as_of,consented=consented)
    raws,enum=collect_activity_files(client,uid,client_uid,as_of,consented=consented)
    activities=activity_days(raws,as_of,zone)
    result=audit(as_of,activities,wellness)
    result["activity_enumeration"]=enum
    return result

def performance_followup(as_of,wellness,observations,*,uid,observation_owner_id,context_reviewed=False,schema_reviewed=False,calendar_alignment_reviewed=False):
    """Separate prospective analysis: trusted reviewer-attested comparable tests only.
    observations carry protocol and setup labels. Never infer comparability from FIT peaks.
    Outcome is aligned with the previous closed date, not the test day's sleep or load.
    """
    if owner(uid)!=owner(observation_owner_id):raise InputError("owner mismatch")
    for flag in (context_reviewed,schema_reviewed,calendar_alignment_reviewed):boolean(flag,"review flag")
    ds=dates90(as_of)
    if set(wellness["days"])!=set(ds):raise InputError("wellness calendar mismatch")
    if not isinstance(observations,list) or len(observations)>90:raise InputError("invalid test observations")
    groups={};seen=set();excluded=0
    for row in observations:
        if not isinstance(row,dict) or set(row)!={"date","protocol_id","setup_id","mean_power_w","comparability_reviewed"}:raise InputError("invalid test observation")
        d=iso_date(row["date"],"test date")
        if str(d) not in ds:raise InputError("test outside window")
        k=(row["protocol_id"],row["setup_id"])
        if any(not isinstance(x,str) or not x or len(x)>100 for x in k):raise InputError("invalid test labels")
        if (d,k) in seen:raise InputError("duplicate test observation")
        seen.add((d,k))
        if not boolean(row["comparability_reviewed"],"comparability"):excluded+=1;continue
        w=number(row["mean_power_w"],"test power",minimum=1,maximum=3000)
        prev=str(d-timedelta(days=1))
        if prev not in ds:excluded+=1;continue
        groups.setdefault(k,[]).append((prev,w))
    reviewed=context_reviewed and schema_reviewed and calendar_alignment_reviewed
    out=[]
    for _,rows in sorted(groups.items()):
        g={"comparable_tests":len(rows),"channels":{}}
        for s in CHANNELS:
            pairs=[(v,w) for d,w in rows if (v:=metric(wellness["days"][d].get(s,{}),s)) is not None]
            g["channels"][s]={"pairs":len(pairs),"spearman_exploratory":spearman(pairs) if reviewed else None}
        out.append(g)
    return {"groups":out,"excluded_tests":excluded,"reviewed_context":reviewed,
       "not_a_performance_prediction":True,"no_training_decision":True,"no_protocol_labels_exported":True}
