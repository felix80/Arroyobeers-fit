"""Owner-scoped incremental quality audit; derived evidence is never prescription."""
from collections import Counter
from datetime import timedelta
from hashlib import sha256
from django.db import transaction
from cycling_observed.observed import candidates
from cycling_calibration_audit.audit import resolve
from garmin_ingest.quality import explicit_review_windows, channel_coverage
from garmin_ingest.store import canonical
from cycling_physiology.archived_metrics import measure
from .activity_series import read_series_row, encrypt, decrypt, derived
from .archived_timing import inspect_timing
from .archived_load import exclude_overlaps
from .device_audit import inspect as inspect_devices
from .models import Activity, ActivitySeries, ActivityQualityCache, DeviceCandidateIdentity, FTPRecord, HRThresholdRecord

VERSION = 2


def evidence(body, day):
    s = body["series"]
    t = inspect_timing(s)
    qualified = (t["quality"] == "qualified_observed_windows" and t["cached_grid_agrees"]
                 and t["local_date_agrees"] and not t["cross_local_date"]
                 and s["local_date"] == day.isoformat())
    windows = candidates(s)[0] if qualified else explicit_review_windows(s)
    _, discipline, channels = inspect_devices(body)
    config = body["metadata"]["recorded_config"]
    ftp, ftp_status = resolve(config, ("configured_ftp_w","session_threshold_power_w"))
    hr, hr_status = resolve(config, ("configured_hrmax_bpm","profile_biking_hrmax_bpm"))
    physiology=None
    if qualified:
        exact=t["grid_status"]=="exact" and s["timer_verified"]
        if exact:
            selected=[(v["start_utc_s"],v["end_utc_s"]) for v in s["timer_grid"]["intervals"]]
        else:
            selected=windows
        physiology=measure(s,selected,exact_active=exact)
    return {"physiology":physiology,"start":t["start"],"end":t["end"],"quality":"qualified" if qualified else
            "explicit_review_only" if windows else "no_safe_windows",
            "issues":t["issues"],"cached_grid_agrees":t["cached_grid_agrees"],
            "date_agrees":t["local_date_agrees"] and s["local_date"]==day.isoformat(),
            "cross_local_date":t["cross_local_date"],"seconds":sum(b-a for a,b in windows),
            "coverage":channel_coverage(s,windows),"discipline":discipline,
            "candidates":{k:{"status":v["status"],"tokens":v["candidates"]} for k,v in channels.items()},
            "ftp_candidate":ftp,"ftp_status":ftp_status,"hrmax_candidate":hr,"hrmax_status":hr_status}


def cache_binding(row):
    # Include encrypted source bytes so corruption/replacement invalidates derived data.
    return canonical(["activity-quality",VERSION,row.activity.user_id,row.activity_id,
                      row.activity.date.isoformat(),row.version,row.source_digest,row.activity.file_digest,
                      row.plain_bytes,row.stored_bytes,sha256(bytes(row.payload)).hexdigest()])


def cached_evidence(row,key,*,write_cache=False,cached_only=False):
    binding=cache_binding(row)
    fingerprint=sha256(binding).hexdigest()
    subkey=derived(key,b"quality-cache-v1")
    existing=ActivityQualityCache.objects.filter(series=row,fingerprint=fingerprint).first()
    if existing is not None:
        try:
            return decrypt(bytes(existing.payload),subkey,binding,existing.plain_bytes),True
        except ValueError:
            pass  # Corrupt cache is disposable; source is independently authenticated.
    if cached_only:
        return None,False
    body=read_series_row(row,key)
    result=evidence(body,row.activity.date)
    if write_cache:
        encrypted,n=encrypt(result,subkey,binding)
        with transaction.atomic():
            current=ActivitySeries.objects.select_for_update().select_related("activity").get(pk=row.pk)
            if cache_binding(current)==binding:
                ActivityQualityCache.objects.update_or_create(series=current,defaults={
                    "fingerprint":fingerprint,"payload":encrypted,"plain_bytes":n})
    return result,False


def audit(user,key,as_of,*,write_cache=False):
    """Evaluate closed dates only. Aggregate without exporting timestamps or health values."""
    all_activities=Activity.objects.filter(user=user,date__lt=as_of).exclude(source="demo")
    days=list(all_activities.values_list("date",flat=True))
    archives=ActivitySeries.objects.filter(activity__in=all_activities).select_related("activity")
    registrations=set(DeviceCandidateIdentity.objects.filter(user=user).values_list("channel","candidate"))
    ftp_history=list(FTPRecord.objects.filter(user=user,date__lt=as_of).order_by("date").values_list("date","watts"))
    hr_dates=list(HRThresholdRecord.objects.filter(user=user,date__lt=as_of).values_list("date",flat=True))
    rows=[]
    counts=Counter()
    for row in archives.iterator(chunk_size=2):
        try:
            result,hit=cached_evidence(row,key,write_cache=write_cache)
            result["day"]=row.activity.date
            rows.append(result)
            counts["cache_hits" if hit else "computed"]+=1
        except (ValueError,TypeError,KeyError,OSError,OverflowError,ActivitySeries.DoesNotExist):
            counts["failed"]+=1
    exclude_overlaps(rows)
    groups={}
    flags=Counter()
    identities={k:Counter() for k in ("power","hr")}
    calibration=Counter()
    for r in rows:
        quality="overlap_review" if r.get("overlap") else r["quality"]
        g=groups.setdefault(quality,{"activities":0,"window_seconds":0,"channels":{}})
        g["activities"]+=1
        g["window_seconds"]+=r["seconds"]
        for k,v in r["coverage"].items():
            c=g["channels"].setdefault(k,Counter())
            c.update({n:x for n,x in v.items() if n!="longest_missing_run_s"})
            c["longest_missing_run_s"]=max(c["longest_missing_run_s"],v["longest_missing_run_s"])
            c["activities_with_channel"]+=v["observed"]>0
            c["activities_with_partial_channel"]+=0<v["observed"]<r["seconds"]
        flags.update(r["issues"])
        flags["db_or_local_date_disagreement"]+=not r["date_agrees"]
        flags["cached_grid_disagreement"]+=not r["cached_grid_agrees"]
        flags["cross_local_date"]+=r["cross_local_date"]
        for k,v in r["candidates"].items():
            identities[k][v["status"]]+=1
            if v["status"]=="single_candidate" and len(v["tokens"])==1:
                identities[k]["owner_reviewed_identity" if (k,v["tokens"][0]) in registrations else "identity_pending"]+=1
        calibration["ftp_"+r["ftp_status"]]+=1
        calibration["hrmax_"+r["hrmax_status"]]+=1
        dated=[w for d,w in ftp_history if d<=r["day"]]
        if dated and r["ftp_candidate"] is not None:
            calibration["ftp_declared_matches" if dated[-1]==r["ftp_candidate"] else "ftp_declared_differs"]+=1
        if any(d<=r["day"] for d in hr_dates):
            calibration["dated_hr_threshold_record_present"]+=1
    n=archives.count()
    calendar={}
    for length in (7,30,90):
        start=as_of-timedelta(days=length)
        recorded=[d for d in days if start<=d]
        readable=[r for r in rows if start<=r["day"]]
        good=Counter(r["day"] for r in readable if r["quality"]=="qualified" and not r.get("overlap"))
        expected=Counter(recorded)
        calendar[str(length)]={"activity_rows":len(recorded),"readable_archives":len(readable),
                               "days_with_all_recorded_rows_qualified":sum(good[d]==v for d,v in expected.items()),
                               "days_without_records_unknown":length-len(expected),"verified_rest_days":0}
    return {"version":VERSION,"activities_closed":len(days),"archived_closed":n,"not_archived":len(days)-n,
            "readable":len(rows),"failed":counts["failed"],"cache_hits":counts["cache_hits"],
            "computed":counts["computed"],"cache_write_requested":write_cache,"quality":groups,
            "issues":flags,"sensor_identity_review":identities,"calibration_evidence":calibration,
            "calendar":calendar,"sample_attribution_confirmed":False,"historical_calibration_confirmed":False,
            "data_repaired":False,"automatic_decision":False,"private_samples_exported":False}
