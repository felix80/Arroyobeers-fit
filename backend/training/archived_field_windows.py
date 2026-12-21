"""Find reviewable paired steady windows, not validated field tests."""
from bisect import bisect_left
from collections import Counter, deque
from cycling_observed.observed import candidates
from .archived_timing import inspect_timing
from .archived_load import exclude_overlaps
from .archived_performance import unique_token
from .device_audit import alias, DISCIPLINES
from .activity_series import read_series
from .models import Activity, ActivitySeries, DeviceCandidateIdentity

DURATION = 1200


def first_steady_run(power, n=DURATION):
    """Match native drift engineering guards; no physiological threshold."""
    if n < 2 or n % 2:
        raise ValueError("even window required")
    if len(power) < n:
        return None
    lo, hi = deque(), deque()
    prefix = [0.]
    for i, p in enumerate(power):
        prefix.append(prefix[-1]+p)
        while lo and power[lo[-1]] >= p:
            lo.pop()
        while hi and power[hi[-1]] <= p:
            hi.pop()
        lo.append(i)
        hi.append(i)
        a=i-n+1
        if a<0:
            continue
        while lo[0]<a:
            lo.popleft()
        while hi[0]<a:
            hi.popleft()
        total=prefix[i+1]-prefix[a]
        mean=total/n
        if mean<=0 or max(abs(power[lo[0]]-mean), abs(power[hi[0]]-mean))>mean*.10:
            continue
        mid=a+n//2
        diff=abs((prefix[i+1]-prefix[mid])-(prefix[mid]-prefix[a]))/(n//2)
        if diff<=mean*.05:
            return a
    return None


def first_window(series):
    """Earliest candidate within a strictly interior contiguous paired run."""
    intervals,_,_,_=candidates(series)
    records=series["records"]
    ts=[r["timestamp_utc_s"] for r in records]
    for a,b in intervals:
        power=[]
        start=None
        last=None
        for row in records[bisect_left(ts,a):bisect_left(ts,b)]:
            timestamp=row["timestamp_utc_s"]
            p,h=row.get("power_w"),row.get("hr_bpm")
            valid=p is not None and h is not None and h>0
            if (not valid or (last is not None and timestamp!=last+1)) and power:
                offset=first_steady_run(power)
                if offset is not None:
                    return start+offset
                power=[]
            if valid:
                if not power:
                    start=timestamp
                power.append(p)
                last=timestamp
            else:
                last=None
        if power:
            offset=first_steady_run(power)
            if offset is not None:
                return start+offset
    return None


def evidence(body,day):
    s=body["series"]
    t=inspect_timing(s)
    r={"day":day,"start":t["start"],"end":t["end"],
       "eligible":t["quality"]=="qualified_observed_windows" and t["cached_grid_agrees"]
       and t["local_date_agrees"] and not t["cross_local_date"] and s["local_date"]==day.isoformat()}
    if not r["eligible"]:
        return r
    meta=body["metadata"]
    p=unique_token(meta,"power")
    h=unique_token(meta,"hr")
    discipline=meta["discipline_candidate"]
    if discipline not in DISCIPLINES:
        raise ValueError("invalid discipline")
    r.update(power_id=p,hr_id=h,discipline=discipline,
             both_channels=bool(t["observed"].get("power_w") and t["observed"].get("hr_bpm")),
             offset=None)
    if p and h and r["both_channels"]:
        candidate=first_window(s)
        if candidate is not None:
            r["offset"]=candidate-s["start_utc_s"]
    return r


def audit_fields(user,key,as_of,*,include_review_dates=False):
    query=ActivitySeries.objects.filter(activity__user=user,activity__date__lt=as_of)
    rows=[]
    failed=0
    for pk,day in query.values_list("activity_id","activity__date").iterator():
        try:
            rows.append(evidence(read_series(user.pk,pk,key),day))
        except Exception:
            failed+=1
    exclude_overlaps(rows)
    registrations={(r.channel,r.candidate) for r in DeviceCandidateIdentity.objects.filter(user=user)}
    days=Counter(Activity.objects.filter(user=user,date__lt=as_of).values_list("date",flat=True))
    counts=Counter()
    groups={}
    handles={}
    for r in sorted(rows,key=lambda x:x["start"],reverse=True):
        counts["readable"]+=1
        if r.get("overlap") or not r["eligible"]:
            counts["excluded_temporal_or_overlap"]+=1
            continue
        counts["qualified"]+=1
        if not r["both_channels"]:
            counts["missing_paired_channels"]+=1
            continue
        if not r["power_id"] or not r["hr_id"]:
            counts["paired_channels_without_two_unique_candidates"]+=1
            continue
        counts["paired_channels_with_two_unique_candidates"]+=1
        if r["offset"] is None:
            counts["no_steady_window_found"]+=1
            continue
        counts["steady_window_candidates"]+=1
        p,h=alias("power",r["power_id"]),alias("hr",r["hr_id"])
        for handle,token in ((p,r["power_id"]),(h,r["hr_id"])):
            if handle in handles and handles[handle]!=token:
                raise ValueError("alias collision")
            handles[handle]=token
        group=groups.setdefault((p,h,r["discipline"]),{
            "power_candidate":p,"hr_candidate":h,"discipline":r["discipline"],
            "power_identity_reviewed":("power",r["power_id"]) in registrations,
            "hr_identity_reviewed":("hr",r["hr_id"]) in registrations,
            "candidate_activities":0,"single_db_activity_dates":0})
        group["candidate_activities"]+=1
        if days[r["day"]]==1:
            group["single_db_activity_dates"]+=1
            if include_review_dates:
                refs=group.setdefault("recent_review_candidates",[])
                if len(refs)<3:
                    refs.append({"date":r["day"].isoformat(),"session_offset_s":r["offset"],"duration_s":DURATION})
    return {"archived_closed":query.count(),"failed":failed,"counts":dict(counts),
            "candidate_groups":[v for _,v in sorted(groups.items())],
            "review_dates_included":include_review_dates,"engineering_window_seconds":DURATION,
            "protocol_conditions_reviewed":False,"source_attribution_confirmed":False,
            "physiological_validation":False,"drift_measured":False,
            "automatic_training_decision":False,"private_samples_exported":False}
