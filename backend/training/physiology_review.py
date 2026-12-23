"""Private, read-only review of explicitly selected archive windows."""
from bisect import bisect_left
from datetime import date
from math import fsum,isfinite
from cycling_observed.observed import candidates
from cycling_physiology.reviewed_power import critical_power,durability_pair
from .activity_series import read_series
from .archived_timing import inspect_timing
from .archived_performance import unique_token
from .archived_durability import work_windows,BANDS,DURATIONS
from .device_audit import alias,DISCIPLINES
from .models import Activity,ActivitySeries,FTPRecord,HRThresholdRecord


def reference_status(user,as_of):
    """Dated declared reference, never a measured threshold or cross-sensor equivalence."""
    ftp=FTPRecord.objects.filter(user=user,date__lte=as_of).order_by("-date").first()
    hr=HRThresholdRecord.objects.filter(user=user,date__lte=as_of).order_by("-date").first()
    def entry(row, fields):
        if row is None:
            return {"status":"missing"}
        age=(as_of-row.date).days
        return {"status":"declared_recent" if age<=180 else "declared_stale",
                "date":row.date.isoformat(),"age_days":age,**{f:getattr(row,f) for f in fields}}
    return {"ftp":entry(ftp,("watts",)),"hr_thresholds":entry(hr,("vt1_bpm","vt2_bpm")),
            "window_days":180,"device_specific_validation":False,
            "physiological_validation":False,"automatic_update":False}


def _day(value,as_of):
    day=date.fromisoformat(value)
    if day>=as_of:
        raise ValueError("date not closed")
    return day


def qualified_session(user,key,day,power_candidate):
    rows=Activity.objects.filter(user=user,date=day).exclude(source="demo")
    if rows.count()!=1:
        raise ValueError("ambiguous session")
    pk=rows.get().pk
    body=read_series(user.pk,pk,key)
    if not body:
        raise ValueError("archive missing")
    s=body["series"]
    t=inspect_timing(s)
    if (t["quality"]!="qualified_observed_windows" or not t["cached_grid_agrees"]
            or not t["local_date_agrees"] or t["cross_local_date"] or s["local_date"]!=day.isoformat()):
        raise ValueError("unqualified session")
    token=unique_token(body["metadata"],"power")
    discipline=body["metadata"]["discipline_candidate"]
    if not token or alias("power",token)!=power_candidate or discipline not in DISCIPLINES:
        raise ValueError("candidate mismatch")
    # Look at neighboring days as well. A session crossing midnight or a
    # corrupt/unknown envelope must not quietly overlap a reviewed effort.
    from datetime import timedelta
    nearby=ActivitySeries.objects.filter(activity__user=user,activity__date__range=(
        day-timedelta(days=1),day+timedelta(days=1))).exclude(activity_id=pk)
    for other in nearby.values_list("activity_id",flat=True):
        b=read_series(user.pk,other,key)
        if b is None:
            raise ValueError("archive unavailable")
        v=b["series"]; a=v["start_utc_s"]; end=a+v["elapsed_seconds"]
        if not isfinite(a) or not isfinite(end) or end<=a or (a<t["end"] and end>t["start"]):
            raise ValueError("invalid or overlapping archive")
        for candidate in b["metadata"]["device_candidates"]["power"]["candidates"]:
            if candidate!=token and alias("power",candidate)==power_candidate:
                raise ValueError("alias collision")
    return body,token,discipline


def window_power(series,offset,n):
    if type(offset) is not int or type(n) is not int or offset<0 or not 1<=n<=3600:
        raise ValueError("invalid window")
    start=series["start_utc_s"]+offset
    end=start+n
    if not any(a<=start and end<=b for a,b in candidates(series)[0]):
        raise ValueError("window outside qualified interior")
    records=series["records"]; ts=[v["timestamp_utc_s"] for v in records]
    selected=records[bisect_left(ts,start):bisect_left(ts,end)]
    if [v["timestamp_utc_s"] for v in selected]!=list(range(start,end)):
        raise ValueError("incomplete grid")
    values=[v.get("power_w") for v in selected]
    if any(type(v) not in (float,int) or not isfinite(v) or v<0 for v in values):
        raise ValueError("missing power")
    return fsum(values)/n


def review_cp(user,key,as_of,data):
    if data.get("protocol_reviewed") is not True:
        raise ValueError("protocol review required")
    tests=data.get("tests")
    if not isinstance(tests,list) or not 3<=len(tests)<=5:
        raise ValueError("three to five tests")
    candidate=data["power_candidate"]
    reviewed=[]
    for test in tests:
        if test.get("maximal_protocol_completed") is not True or test.get("sensor_and_conditions_reviewed") is not True:
            raise ValueError("review required")
        day=_day(test["date"],as_of)
        duration=test["duration_s"]
        if type(duration) is not int or not 120<=duration<=900:
            raise ValueError("invalid duration")
        body,token,discipline=qualified_session(user,key,day,candidate)
        reviewed.append({"date":day,"candidate":token,"discipline":discipline,"duration_s":duration,
            "mean_w":window_power(body["series"],test["session_offset_s"],duration),
            "maximal_protocol_completed":True,"sensor_and_conditions_reviewed":True})
    return critical_power(reviewed,protocol_reviewed=True)


def review_durability(user,key,as_of,data):
    if any(data.get(k) is not True for k in ("efforts_comparable_reviewed","early_condition_reviewed","sensor_and_conditions_reviewed")):
        raise ValueError("review required")
    day=_day(data["date"],as_of)
    body,_,_=qualified_session(user,key,day,data["power_candidate"])
    n=data["duration_s"]; first=data["early_offset_s"]; last=data["late_offset_s"]
    if (type(n) is not int or n not in DURATIONS or type(first) is not int or type(last) is not int
            or first<0 or last<first+n):
        raise ValueError("invalid pair")
    peaks=work_windows(body["series"])["peaks"]
    early=peaks.get((n,0))
    late=next((p for (d,i),p in peaks.items() if d==n and BANDS[i]>=1500 and p["offset"]==last),None)
    if early is None or early["offset"]!=first or late is None:
        raise ValueError("review candidates do not match")
    # Work windows stop at the first missing core sample.
    return {"status":"owner_reviewed_pair_descriptive","duration_s":n,
            "metrics":durability_pair(early["w"],late["w"],early["prior_core_kj"],late["prior_core_kj"],
                                      conditions_reviewed=True),
            "maximal_efforts_measured":False,"sample_source_confirmed":False,
            "historical_calibration_confirmed":False,"automatic_decision":False}


def review(user,key,as_of,data):
    kind=data.get("kind")
    if kind=="critical_power":
        result=review_cp(user,key,as_of,data)
    elif kind=="durability":
        result=review_durability(user,key,as_of,data)
    else:
        raise ValueError("unsupported review")
    return dict(result,kind=kind,calendar_confirmed=False,private_samples_exported=False,
                persisted=False,learning_update=False,physiological_validation=False)
