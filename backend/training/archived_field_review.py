"""Owner-reviewed single-window arithmetic, not a calendar/physiology validation."""
from math import isfinite
from cycling_physiology.profile import paired_ratio_metrics
from .activity_series import read_series
from .archived_field_windows import evidence, DURATION
from .device_audit import alias
from .models import Activity, ActivitySeries


def review_window(user,key,day,offset,power_alias,hr_alias,*,owner_reviewed=False,include_values=False):
    if not owner_reviewed:
        raise ValueError("review required")
    if type(offset) is not int or offset < 0:
        raise ValueError("invalid offset")
    selected=Activity.objects.filter(user=user,date=day)
    if selected.count()!=1:
        raise ValueError("not a unique recorded session")
    pk=selected.get().pk
    body=read_series(user.pk,pk,key)
    if not body:
        raise ValueError("archive missing")
    r=evidence(body,day)
    if (not r["eligible"] or r.get("offset")!=offset
            or r.get("discipline")!="indoor" or not r.get("power_id") or not r.get("hr_id")
            or alias("power",r["power_id"])!=power_alias or alias("hr",r["hr_id"])!=hr_alias):
        raise ValueError("candidate no longer matches")
    # Check every archived envelope, including those not eligible for advanced metrics.
    # A missing nonarchived activity still prevents any complete-calendar claim.
    for other in ActivitySeries.objects.filter(activity__user=user).exclude(activity_id=pk).values_list("activity_id",flat=True).iterator():
        other_body=read_series(user.pk,other,key)
        s=other_body["series"]
        for channel,token in (("power",r["power_id"]),("hr",r["hr_id"])):
            for candidate in other_body["metadata"]["device_candidates"][channel]["candidates"]:
                if candidate!=token and alias(channel,candidate)==alias(channel,token):
                    raise ValueError("alias collision")
        start=s["start_utc_s"]
        end=start+s["elapsed_seconds"]
        if not isfinite(start) or not isfinite(end) or end<=start:
            raise ValueError("invalid archive envelope")
        if start<r["end"] and end>r["start"]:
            raise ValueError("overlapping archive")
    s=body["series"]
    start=s["start_utc_s"]+offset
    records=[v for v in s["records"] if start<=v["timestamp_utc_s"]<start+DURATION]
    if [v["timestamp_utc_s"] for v in records]!=list(range(start,start+DURATION)):
        raise ValueError("incomplete timestamp grid")
    p=[v.get("power_w") for v in records]
    h=[v.get("hr_bpm") for v in records]
    if any(type(v) not in (int,float) or not isfinite(v) or v<0 for v in p) or any(type(v) not in (int,float) or not isfinite(v) or v<=0 for v in h):
        raise ValueError("incomplete paired samples")
    metrics=paired_ratio_metrics(p,h)
    return {"status":"owner_reviewed_window_descriptive","duration_s":DURATION,
            "paired_observed_samples":len(records),"warmup_and_conditions_owner_reviewed":True,
            "sensor_use_owner_reported":True,"sample_source_confirmed":False,
            "candidate_aliases_match":True,"archived_overlap_found":False,
            "calendar_confirmed":False,"verified_calendar_days":0,
            "missing_samples_imputed":False,"ratio_computed":True,
            "metrics":metrics if include_values else None,"aggregate_values_included":include_values,
            "physiological_validation":False,"automatic_training_decision":False,
            "learning_update":False,"private_samples_exported":False}
