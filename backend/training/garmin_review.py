"""Private, read-only candidate evidence; explicit owner identity review."""
from django.db import transaction
from django.utils import timezone
from .activity_series import load_key
from .archived_quality import cached_evidence
from .device_audit import alias,register
from .models import ActivitySeries,DeviceCandidateIdentity

FIELDS={"power":"power_w","hr":"hr_bpm"}

def evidence(activity):
    row=ActivitySeries.objects.filter(activity=activity,activity__user=activity.user).select_related("activity").first()
    if row is None:return {"status":"not_archived","channels":[]},{}
    result,_=cached_evidence(row,load_key(),cached_only=True)
    if result is None:return {"status":"review_pending","channels":[]},{}
    registrations={(x.channel,x.candidate):x for x in DeviceCandidateIdentity.objects.filter(user=activity.user)}
    channels=[];eligible={}
    for channel,info in result["candidates"].items():
        names=[]
        for token in info["tokens"]:
            a=alias(channel,token)
            identity=registrations.get((channel,token))
            can_review=(info["status"]=="single_candidate" and len(info["tokens"])==1
                        and result["coverage"].get(FIELDS[channel],{}).get("observed",0)>0
                        and activity.date<timezone.localdate() and result["date_agrees"]
                        and not result["cross_local_date"])
            if can_review:eligible[a]=(channel,token)
            names.append({"alias":a,"label":identity.label if identity else None,
                          "device_type":identity.device_type if identity else None,
                          "can_review":can_review and identity is None})
        channels.append({"channel":channel,"status":info["status"],"candidates":names})
    return {"status":"cached","channels":channels,"sample_source_confirmed":False,
            "cross_sensor_calibration":False},eligible

@transaction.atomic
def confirm(activity,body):
    if (not isinstance(body,dict) or set(body)!={"alias","label","device_type","confirm"} or
        body["confirm"] is not True or not all(isinstance(body[k],str) for k in ("alias","label","device_type"))):
        raise ValueError("invalid review")
    # Re-read evidence; never accept an arbitrary token or label as proof.
    _,eligible=evidence(activity)
    register(activity.user,eligible,body["alias"],body["label"],body["device_type"],activity.date)
    return evidence(activity)[0]
