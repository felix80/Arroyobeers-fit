"""Segment-safe descriptive profile; explicit boundary between evidence and prescription."""
from bisect import bisect_left
from collections import Counter,defaultdict
from datetime import timedelta,datetime,timezone
from zoneinfo import ZoneInfo
from math import floor,fsum
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from time import perf_counter
from hashlib import sha256
from cycling_engine.metrics import InputError,number,iso_date,classify_power,hr_zones
from cycling_analysis.analysis import DURATIONS,DISCIPLINES,observed_peaks
from garmin_ingest import decode,Store
from garmin_ingest.store import owner,ident
from garmin_ingest.timing import reconcile,START,STOP,STOP_ALL

VERSION="0.14.0"
def rd(v):return round(v,4) if v is not None else None
def require(ok,msg):
    if not ok:raise InputError(msg)
def flag(v,n):require(type(v) is bool,n+" must be boolean");return v
def lap_check(s):
    ev=s.get("summary_timing_evidence") or {};laps=ev.get("laps",[])
    if not laps:return {"status":"unavailable","lap_count":0}
    count=ev.get("num_laps");idx=ev.get("first_lap_index")
    if (count is not None and count!=len(laps)) or (idx is not None and idx!=0):
        return {"status":"not_comparable","lap_count":len(laps),"reason":"lap_membership_unverified"}
    try:
        timers=[number(x["total_timer_time"],"lap timer",maximum=604800) for x in laps]
        elapsed=[number(x["total_elapsed_time"],"lap elapsed",maximum=604800) for x in laps]
        starts=[x["start_time"] for x in laps]
        if starts[0]!=s["start_utc_s"] or any(b<=a or a+elapsed[i]>b+1 for i,(a,b) in enumerate(zip(starts,starts[1:]))) or any(t>e for t,e in zip(timers,elapsed)):
            return {"status":"not_comparable","lap_count":len(laps),"reason":"lap_order_or_duration"}
    except (KeyError,InputError,TypeError):
        return {"status":"not_comparable","lap_count":len(laps),"reason":"lap_fields_missing"}
    dt=fsum(timers)-s["timer_seconds"];de=fsum(elapsed)-s["elapsed_seconds"]
    # One millisecond per summary for rounding; no independent ground truth.
    permitted=.001*(len(laps)+1)+1e-8
    return {"status":"summary_agreement" if abs(dt)<=permitted and abs(de)<=permitted else "summary_disagreement",
        "lap_count":len(laps),"timer_difference_s":rd(dt),"elapsed_difference_s":rd(de),"not_independent_validation":True}

def candidates(s):
    """Pair explicit events, separately from summary. No reconstruction.
    Unknown/unordered topology blocks all candidates; disagreement only restricts their use.
    """
    t0=s["start_utc_s"];end=t0+s["elapsed_seconds"];prev=None;start=None;pairs=[];last=None;redundant=0
    for e in s["timer_events"]:
        t=e["timestamp_utc_s"];k=e["kind"]
        if t<t0 or (prev is not None and t<prev):return [],"event_topology_invalid",None,0
        prev=t
        if k in START:
            if start is not None:return [],"event_topology_invalid",None,0
            start=t
        elif k in STOP:
            if start is None:
                if k in STOP_ALL and last in STOP_ALL and pairs:redundant+=1
                else:return [],"event_topology_invalid",None,0
            else:
                if t<=start:return [],"event_topology_invalid",None,0
                pairs.append((start,t));start=None
        else:return [],"event_topology_invalid",None,0
        last=k
    if start is not None or not pairs or pairs[0][0]!=t0:return [],"event_topology_invalid",None,0
    total=fsum(b-a for a,b in pairs)
    # Strictly interior integer timestamps of both Session envelope and explicit run.
    # Exclude first and last second of each run, no tolerance expansion of the envelope.
    intervals=[(max(t0+1,a+1),min(floor(end)-1,b-1)) for a,b in pairs]
    return [(a,b) for a,b in intervals if a<b],"paired",total,redundant

def link_meta(meta):
    require(isinstance(meta,dict),"metadata object required")
    allow={"activity_id","fit_sha256","discipline","power_source_id","hr_source_id","attribution_reviewed","ftp_w_at_session","ftp_confirmed_at_session","hr_thresholds_at_session","hr_max_at_session","hrmax_confirmed_at_session","mass_kg_at_session","mass_confirmed_at_session"}
    require(not set(meta)-allow,"unknown metadata fields")
    reviewed=flag(meta.get("attribution_reviewed",False),"attribution_reviewed")
    ps=meta.get("power_source_id");hs=meta.get("hr_source_id")
    for v in (ps,hs):
        if v is not None:ident(v)
    ftp=meta.get("ftp_w_at_session");mass=meta.get("mass_kg_at_session");hrmax=meta.get("hr_max_at_session")
    if ftp is not None:ftp=number(ftp,"ftp",minimum=1,maximum=3000)
    if mass is not None:mass=number(mass,"mass",minimum=20,maximum=350)
    if hrmax is not None:hrmax=number(hrmax,"hrmax",minimum=1,maximum=300)
    ftp_ok=flag(meta.get("ftp_confirmed_at_session",False),"ftp_confirmed")
    mass_ok=flag(meta.get("mass_confirmed_at_session",False),"mass_confirmed")
    hrmax_ok=flag(meta.get("hrmax_confirmed_at_session",False),"hrmax_confirmed")
    hr=meta.get("hr_thresholds_at_session")
    hz=hr_zones(hrmax if hrmax_ok else None,hr) if hr is not None else None
    return {"power_source_id":ps if reviewed else None,"hr_source_id":hs if reviewed else None,
        "ftp":ftp if ftp_ok else None,"mass":mass if mass_ok else None,"hrmax":hrmax if hrmax_ok else None,
        "hr_zones":hz if hz and hz["status"]=="confirmed" else None}
def inspect_activity(s,meta=None):
    """Trusted normalized object; inspect_linked is the owner-bound public backend entry."""
    meta={} if meta is None else meta;m=link_meta(meta)
    disc=meta.get("discipline",s["discipline"]);require(isinstance(disc,str) and disc in DISCIPLINES,"invalid discipline")
    grid=reconcile(s) # Recompute; don't trust a cached grid flag.
    lap=lap_check(s);ints,top,raw_total,redundant=candidates(s)
    usable=grid["status"] in ("exact","reconciled_integer_grid") and lap["status"]!="summary_disagreement" and top=="paired"
    quality="qualified_observed_windows" if usable else "local_candidates_review_only" if ints else "no_safe_candidates"
    records=s["records"];ts=[v["timestamp_utc_s"] for v in records];require(len(ts)==len(set(ts)) and ts==sorted(ts),"record timestamps invalid")
    fields=("power_w","hr_bpm","cadence_rpm")
    total=0;counts=Counter();sums=Counter();windows={};zones=Counter();domains=Counter();hrbands=Counter();hr_above=False
    for i,(a,b) in enumerate(ints):
        n=b-a;total+=n
        require(total<=604800,"candidate seconds limit")
        left,right=bisect_left(ts,a),bisect_left(ts,b)
        ps=[None]*n
        for r in records[left:right]:
            for f in fields:
                v=r.get(f)
                if v is None or (f=="hr_bpm" and v<=0):continue
                counts[f]+=1;sums[f]+=v
                if f=="power_w":
                    ps[r["timestamp_utc_s"]-a]=v
                    if usable and m["power_source_id"] and m["ftp"]:zones[classify_power(v,m["ftp"])]+=1
                if f=="hr_bpm" and usable and m["hr_source_id"]:
                    if m["hrmax"]:
                        if v>m["hrmax"]:hr_above=True
                        else:
                            ratio=v/m["hrmax"]
                            band="below_50pct" if ratio<.5 else "H1" if ratio<.6 else "H2" if ratio<.7 else "H3" if ratio<.8 else "H4" if ratio<.9 else "H5"
                            hrbands[band]+=1
                    if m["hr_zones"]:
                        hz=m["hr_zones"]
                        domains["D1" if v<hz["lt1_bpm"] else "D2" if v<hz["lt2_bpm"] else "D3"]+=1
        for n,p in observed_peaks(ps).items():
            old=windows.get(n)
            if old:
                valid=old["valid_windows"]+p["valid_windows"]
            else:valid=p["valid_windows"]
            if old is None or p["w"]>old["w"]:
                windows[n]={"w":p["w"],"start_utc_s":a+p["start_s"],"candidate_index":i}
            windows[n]["valid_windows"]=valid
    if hr_above:domains.clear();hrbands.clear()
    def pct(c):return {k:rd(100*v/sum(c.values())) for k,v in c.items()} if c else None
    # Per-file descriptive peaks remain visible for review even without sensor attribution.
    power_records={str(k):{"w":rd(v["w"]),"valid_windows":v["valid_windows"],"start_utc_s":v["start_utc_s"],"candidate_index":v["candidate_index"]}
        for k,v in sorted(windows.items())}
    return {"version":VERSION,"quality":quality,"grid_status":grid["status"],"grid_issues":grid["issues"],"lap_check":lap,
        "reported_timer_s":s["timer_seconds"],"paired_event_seconds":raw_total,"paired_minus_reported_s":rd(raw_total-s["timer_seconds"]) if raw_total is not None else None,
        "redundant_stop_all":redundant,"candidate_core_seconds":total,"candidate_count":len(ints),
        "observed_sample_counts":{f:counts[f] for f in fields},"missing_core_samples":{f:total-counts[f] for f in fields},
        "coverage_pct":{f:rd(100*counts[f]/total) if total else None for f in fields},
        "mean_observed":{f:rd(sums[f]/counts[f]) if counts[f] else None for f in fields},
        "observed_power_sum_kj_not_total_work":rd(sums["power_w"]/1000) if counts["power_w"] else None,
        "power_records":power_records,"power_source_id":m["power_source_id"],"hr_source_id":m["hr_source_id"],"discipline":disc,
        "mass_kg_at_session":m["mass"],"profile_eligible":bool(usable and m["power_source_id"] and power_records),
        "power_zone_observed_samples":dict(zones) if zones else None,"power_zone_pct_of_observed":pct(zones),"power_zone_calibration_ftp_w":m["ftp"] if zones else None,
        "hr_domain_observed_samples":dict(domains) if domains else None,"hr_domain_pct_of_observed":pct(domains),"hrmax_band_observed_samples":dict(hrbands) if hrbands else None,"hrmax_band_pct_of_observed":pct(hrbands),
        "hrmax_band_calibration_bpm":m["hrmax"] if hrbands else None,"hr_domain_reason":"observations_above_confirmed_hrmax" if hr_above else None,
        "whole_session_metrics":None,"np":None,"tss":None,"automatic_prescription":False,"automatic_ftp_update":False}

def inspect_linked(store,expected_user_id,link):
    m=link_meta(link);aid=ident(link.get("activity_id"));row=store.get(owner(expected_user_id),aid)
    require(row is not None,"activity unavailable for owner")
    s=row["series"];require(s["fit_sha256"]==link.get("fit_sha256"),"backend FIT digest mismatch")
    return dict(inspect_activity(s,link),activity_id=aid,date=s["local_date"])
def build_profile(store,expected_user_id,payload):
    """Longitudinal observations only; never persists a change to athlete profile."""
    uid=owner(expected_user_id);require(isinstance(payload,dict) and set(payload)=={"as_of","activity_links"},"invalid profile request")
    asof=iso_date(payload["as_of"],"as_of");require(asof.toordinal()>90,"invalid as_of")
    links=payload["activity_links"];require(isinstance(links,list) and len(links)<=1000,"activity links invalid")
    seen=set();digests=set();rows=[];total=0
    for link in links:
        # Validate source metadata and independently linked FIT before computing.
        link_meta(link);aid=ident(link.get("activity_id"));dig=link.get("fit_sha256")
        require(isinstance(dig,str) and len(dig)==64 and all(c in "0123456789abcdef" for c in dig),"invalid FIT digest")
        require(aid not in seen and dig not in digests,"duplicate activity or FIT")
        row=store.get(uid,aid);require(row is not None and row["series"]["fit_sha256"]==dig,"activity unavailable or digest mismatch")
        s=row["series"];d=iso_date(s["local_date"],"activity date")
        require(asof-timedelta(days=90)<=d<asof,"activity outside closed 90 days")
        end=datetime.fromtimestamp(s["start_utc_s"]+s["elapsed_seconds"],timezone.utc).astimezone(ZoneInfo(s["timezone"]))
        require(end.date()<asof or (end.date()==asof and end.hour==end.minute==end.second==end.microsecond==0),"activity extends into open day")
        total+=len(s["records"])+int(s["elapsed_seconds"])
        require(total<=2_000_000,"request sample budget exceeded")
        seen.add(aid);digests.add(dig)
        rows.append(dict(inspect_activity(s,link),activity_id=aid,date=d.isoformat()))
    groups={}
    for name,length,offset in (("last_30",30,0),("previous_30",30,30),("last_90",90,0)):
        by=defaultdict(list)
        for r in rows:
            age=(asof-iso_date(r["date"],"date")).days
            if r["profile_eligible"] and offset<age<=offset+length:by[(r["discipline"],r["power_source_id"])].append(r)
        gg=[]
        for (disc,sensor),rr in sorted(by.items()):
            best={}
            for n in DURATIONS:
                recs=[(r,r["power_records"][str(n)]) for r in rr if str(n) in r["power_records"]]
                if not recs:continue
                r,p=min(recs,key=lambda x:(-x[1]["w"],x[0]["date"],x[0]["activity_id"]))
                best[str(n)]=dict(p,activity_id=r["activity_id"],date=r["date"],eligible_activities=len(recs),
                    valid_windows=sum(p["valid_windows"] for _,p in recs),
                    w_per_kg_at_absolute_record=rd(p["w"]/r["mass_kg_at_session"]) if r["mass_kg_at_session"] else None)
            gg.append({"discipline":disc,"power_source_id":sensor,"records":best})
        groups[name]=gg
    old={(r["discipline"],r["power_source_id"]):r["records"] for r in groups["previous_30"]};changes=[]
    for r in groups["last_30"]:
        prev=old.get((r["discipline"],r["power_source_id"]),{})
        for n,p in r["records"].items():
            if n in prev and prev[n]["w"]>0:
                changes.append({"discipline":r["discipline"],"power_source_id":r["power_source_id"],"duration_s":int(n),
                    "observed_change_pct":rd(100*(p["w"]/prev[n]["w"]-1)),"recent_eligible_activities":p["eligible_activities"],"previous_eligible_activities":prev[n]["eligible_activities"]})
    return {"version":VERSION,"rows":rows,"power_records":groups,"observed_changes":changes,
        "no_complete_calendar_claim":True,"not_capacity_estimate":True,"automatic_prescription":False,"automatic_ftp_update":False}
def run_pilot(paths,zone):
    files=list(paths);require(1<=len(files)<=200,"invalid file count")
    rows=[];seen=set();start=perf_counter()
    with TemporaryDirectory() as t,Store(Path(t)/"private",token_bytes(32)) as st:
        for i,p in enumerate(files,1):
            raw=Path(p).read_bytes();dig=sha256(raw).hexdigest()
            if dig in seen:continue
            seen.add(dig)
            s=decode(raw,zone);st.put(1,str(i),raw,s)
            r=inspect_linked(st,1,{"activity_id":str(i),"fit_sha256":dig})
            rows.append(r)
    by=Counter(r["quality"] for r in rows)
    reviewed=[r for r in rows if r["quality"]=="local_candidates_review_only"]
    good=[r for r in rows if r["quality"]=="qualified_observed_windows"]
    def summary(rs):
        return {"activities":len(rs),"candidate_core_seconds":sum(r["candidate_core_seconds"] for r in rs),
            "power_samples":sum(r["observed_sample_counts"]["power_w"] for r in rs),
            "hr_samples":sum(r["observed_sample_counts"]["hr_bpm"] for r in rs),
            "power_curve_activities":sum(bool(r["power_records"]) for r in rs),
            "power_20min_activities":sum("1200" in r["power_records"] for r in rs),
            "power_60min_activities":sum("3600" in r["power_records"] for r in rs),
            "lap_status_counts":dict(Counter(r["lap_check"]["status"] for r in rs))}
    return {"version":VERSION,"files":len(files),"processed":len(rows),"quality_counts":dict(by),"qualified":summary(good),
        "review_only":summary(reviewed),"review_discrepancies_s":sorted(r["paired_minus_reported_s"] for r in reviewed if r["paired_minus_reported_s"] is not None),
        "profile_eligible":sum(r["profile_eligible"] for r in rows),"power_zones_activities":sum(r["power_zone_observed_samples"] is not None for r in rows),
        "hr_domains_activities":sum(r["hr_domain_observed_samples"] is not None for r in rows),
        "hrmax_band_activities":sum(r["hrmax_band_observed_samples"] is not None for r in rows),"elapsed_s":rd(perf_counter()-start),
        "no_live_garmin":True,"no_sensor_attestation":True,"not_raspberry_benchmark":True,"no_automatic_prescription":True}
