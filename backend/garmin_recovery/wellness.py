"""Read-only Personal API adapter and provisional strict normalization.
No credentials or raw payloads printed. Actual account response not validated yet.
"""
from datetime import timedelta,date
from statistics import median,mean
from urllib.parse import urlencode
import json
from cycling_engine.metrics import InputError,iso_date,number
from garmin_ingest.store import owner

class PersonalHealthAdapter:
    """Wrap the historical already-authorized PersonalAPI._get, no credential handling here."""
    def __init__(self,client):self.client=client
    def get(self,path,params=None):
        target=path+("?" + urlencode(params) if params else "")
        data=self.client._get(target,4*1024*1024)
        if not isinstance(data,bytes):raise InputError("expected bounded JSON bytes")
        return json.loads(data)
    def get_daily_sleep_summaries(self,start,end):
        return self.get("/sleep-service/sleep/dailySleepSummariesByDate",{"startDate":start,"endDate":end})
    def get_daily_hrv_summaries(self,start,end):
        return self.get(f"/hrv-service/hrv/daily/{start}/{end}")
    def get_daily_summaries(self,start,end):
        return self.get("/usersummary-service/v2/dailysummaries",{"startDate":start,"endDate":end})
    def get_weight_measurements(self,start,end):
        return self.get(f"/weight-service/weight/range/{start}/{end}",{"includeAll":"true"})
    def get_heart_rate_zones(self):return self.get("/biometric-service/heartRateZones/v2")

def date_range(start,end,as_of):
    a,b,c=(iso_date(x,"date") for x in (start,end,as_of))
    if not a<=b<c or (b-a).days>=31:raise InputError("1–31 closed calendar days required")
    return [str(a+timedelta(days=i)) for i in range((b-a).days+1)]
def value(d,k,lo,hi):
    v=d.get(k)
    if v is None:return None
    return number(v,k,minimum=lo,maximum=hi)
def sleep_row(d):
    # Candidate DTO fields from published/observed contract; any unknown payload stays unverified.
    fields={"sleep_seconds":("sleepTimeSeconds",1,86400),"deep_seconds":("deepSleepSeconds",0,86400),
        "light_seconds":("lightSleepSeconds",0,86400),"rem_seconds":("remSleepSeconds",0,86400),"awake_seconds":("awakeSleepSeconds",0,86400)}
    out={k:value(d,*v) for k,v in fields.items()}
    if out["sleep_seconds"] is None:raise InputError("missing sleep duration")
    checked=d.get("sleepWindowConfirmed")
    if checked is not None and type(checked) is not bool:raise InputError("invalid sleep confirmation")
    out["provider_window_confirmed"]=checked
    # Stage sums are not repaired; only retain a consistent stage set.
    known=[out[k] for k in ("deep_seconds","light_seconds","rem_seconds")]
    if all(v is not None for v in known) and abs(sum(known)-out["sleep_seconds"])>60:
        for k in ("deep_seconds","light_seconds","rem_seconds"):out[k]=None
        out["stage_consistency"]="unresolved"
    else:out["stage_consistency"]="consistent_or_partial"
    score=d.get("sleepScores")
    score=score.get("overall") if isinstance(score,dict) else None
    out["sleep_score"]=value(score,"value",0,100) if isinstance(score,dict) else None
    return out
def hrv_row(d):
    out={"overnight_hrv_ms":value(d,"lastNightAvg",1,1000),"provider_weekly_avg_ms":value(d,"weeklyAvg",1,1000),
         "provider_highest_5min_ms":value(d,"lastNight5MinHigh",1,1000)}
    if out["overnight_hrv_ms"] is None:raise InputError("missing overnight HRV")
    status=d.get("status")
    out["provider_status"]=status if isinstance(status,str) and status.lower() in ("balanced","unbalanced","low","poor","none","unknown") else None
    baseline=d.get("baseline")
    if isinstance(baseline,dict):
        low=value(baseline,"balancedLow",1,1000);high=value(baseline,"balancedUpper",1,1000)
        if low is not None and high is not None and low<=high:out["provider_baseline_ms"]=[low,high]
    out["not_exercise_rr_or_computed_rmssd"]=True
    return out
def daily_row(d):
    # Actual personal-account response shape observed in a 90-day schema-only probe.
    # No substitution of daily minimum or average for resting HR.
    flat=value(d,"restingHeartRate",1,300)
    heart=d.get("heartRate")
    nested=value(heart,"restingValue",1,300) if isinstance(heart,dict) else None
    if flat is not None and nested is not None and flat!=nested:
        raise InputError("conflicting resting HR fields")
    out={"resting_hr_bpm":nested if nested is not None else flat,
         "stress_avg":value(d,"averageStressLevel",0,100)}
    if all(v is None for v in out.values()):raise InputError("missing recognized daily data")
    return out

def stream_rows(raw,wrapper,fn,dates):
    if wrapper is not None:
        if not isinstance(raw,dict) or wrapper not in raw:raise InputError("unrecognized response schema")
        raw=raw[wrapper]
    if not isinstance(raw,list) or len(raw)>1000:raise InputError("unrecognized response list")
    result={};invalid=set()
    for d in raw:
        if not isinstance(d,dict):raise InputError("invalid response row")
        day=d.get("calendarDate")
        if day not in dates:raise InputError("out-of-range or missing provider date")
        if day in result or day in invalid:raise InputError("duplicate provider date")
        try:result[day]=fn(d)
        except InputError:invalid.add(day)
    return result,invalid
def fetch_recovery(client,expected_user_id,client_owner_id,start,end,as_of,*,consented=False):
    uid=owner(expected_user_id)
    if owner(client_owner_id)!=uid or consented is not True:raise InputError("bound account and explicit wellness consent required")
    dates=date_range(start,end,as_of);out={"days":{d:{} for d in dates},"sources":{},"not_live_validated_schema":True}
    for name,method,wrapper,fn in (("sleep","get_daily_sleep_summaries",None,sleep_row),
         ("hrv","get_daily_hrv_summaries","hrvSummaries",hrv_row),("daily","get_daily_summaries","data",daily_row)):
        try:raw=getattr(client,method)(start,end)
        except Exception as e:
            status=getattr(e,"code",None) or getattr(e,"status_code",None)
            status=status if type(status) is int and status in (401,403,404,429,500,502,503) else None
            out["sources"][name]={"status":"request_failed","http_status":status};continue
        try:rows,invalid=stream_rows(raw,wrapper,fn,dates)
        except (InputError,TypeError):out["sources"][name]={"status":"schema_review_required"};continue
        for d in dates:
            out["days"][d][name]={"status":"observed","metrics":rows[d]} if d in rows else {"status":"invalid_or_missing_fields" if d in invalid else "missing","metrics":None}
        out["sources"][name]={"status":"parsed_candidate_schema","observed_days":len(rows),"invalid_days":len(invalid),"requested_days":len(dates)}
    out["automatic_training_decision"]=False
    return out

def review_trends(report,*,comparable_device_context_reviewed=False):
    """Descriptive 7-day vs previous 21-day median of nightly HRV; no threshold or readiness score."""
    if type(comparable_device_context_reviewed) is not bool:raise InputError("review flag must be bool")
    days=sorted(report["days"])
    if len(days)<28:return {"status":"insufficient_calendar","automatic_training_decision":False}
    days=days[-28:]
    if any((date.fromisoformat(b)-date.fromisoformat(a)).days!=1 for a,b in zip(days,days[1:])):return {"status":"insufficient_calendar","automatic_training_decision":False}
    def values(ds,stream,key):
        result=[]
        for d in ds:
            row=report["days"][d].get(stream,{})
            if row.get("status")=="observed":
                m=row.get("metrics",{})
                if stream=="sleep" and m.get("provider_window_confirmed") is not True:continue
                x=m.get(key)
                if x is not None:result.append(x)
        return result
    h1=values(days[-7:],"hrv","overnight_hrv_ms");h0=values(days[:-7],"hrv","overnight_hrv_ms")
    sleep=values(days[-7:],"sleep","sleep_seconds");rhr=values(days[-7:],"daily","resting_hr_bpm")
    ok=comparable_device_context_reviewed and len(h1)>=5 and len(h0)>=14 and bool(values(days[-1:],"hrv","overnight_hrv_ms"))
    return {"status":"descriptive_trend" if ok else "context_or_coverage_missing",
      "hrv_recent_sample_count":len(h1),"hrv_baseline_sample_count":len(h0),
      "recent_hrv_median_ms":round(median(h1),3) if ok else None,"prior_hrv_median_ms":round(median(h0),3) if ok else None,
      "recent_hrv_change_pct":round(100*(median(h1)/median(h0)-1),3) if ok else None,
      "sleep_observed_nights":len(sleep),"sleep_mean_hours":round(mean(sleep)/3600,3) if len(sleep)>=5 else None,
      "resting_hr_observed_days":len(rhr),"resting_hr_mean_bpm":round(mean(rhr),3) if len(rhr)>=5 else None,
      "not_a_diagnosis_or_readiness_score":True,"automatic_training_decision":False}
