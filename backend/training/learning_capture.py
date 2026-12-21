"""Owner-authorized reviewed entries for the prospective archive.

Trusted backend boundary only, not a view or scheduler. The caller must
verify current independent learning consent; recovery consent alone is
insufficient. No Garmin requests. Never promote a missing day to rest.
"""
from datetime import timedelta
from django.utils import timezone
from cycling_engine import InputError
from cycling_prospective.archive import ObservationArchive, normalize
from cycling_longitudinal.pilot import CHANNELS, metric
from .garmin_wellness import current_recovery_report


def _authorize(user,archive,consented):
    if (consented is not True or not isinstance(archive,ObservationArchive)
            or not user.is_active or user.is_superuser or user.username.lower()=="demo"):
        raise InputError("specific learning consent required")
    archive.authorize(user.pk,consented)


def capture_reviewed_load(user,archive,day,*,status,value,context,calendar_reviewed=False,consented=False):
    """Manual owner attestation, not automatic classification of DB activity."""
    _authorize(user,archive,consented)
    if calendar_reviewed is not True or status not in ("complete","rest","unknown"):
        raise InputError("explicit closed-day review required")
    row=normalize({"kind":"load","metric":"duration_minutes","date":str(day),"context":context,
                   "status":status,"value":value,"reviewed":status!="unknown"})
    return archive.append_batch(user.pk,[row],consented=True)


def capture_recovery_candidates(user,archive,*,contexts,consented=False):
    """Capture only current authorized snapshot, without claiming schema or context review.

    Date of availability comes from archive clock, never from measurement date.
    Do not overwrite a reviewed observation with a repeated unreviewed candidate.
    """
    _authorize(user,archive,consented)
    if not isinstance(contexts,dict) or set(contexts)!=set(CHANNELS):
        raise InputError("explicit channel contexts required")
    today=timezone.localdate()
    report=current_recovery_report(user,today)
    if report is None:
        return {"status":"no_authorized_current_snapshot","added":0,"private_values_exported":False}
    expected={str(today-timedelta(days=i)) for i in range(1,29)}
    if report.get("as_of")!=str(today) or set(report["days"])!=expected:
        raise InputError("invalid current recovery window")
    rows=[]
    # This is intended for use under the backend's owner-scoped lock. Never
    # infer an existing reviewed entry's current comparability from re-sync.
    existing,_=archive.scan()
    latest={(r["kind"],r["metric"],r["date"]):r for _,r in existing}
    for day,streams in sorted(report["days"].items()):
        for channel,(name,*_) in CHANNELS.items():
            previous=latest.get(("outcome",name,day))
            value=metric(streams.get(channel,{}),channel)
            if (previous is not None and previous["reviewed"] and previous["value"]==value
                    and previous["context"]==contexts[channel]):
                continue
            if value is not None:
                rows.append(normalize({"kind":"outcome","metric":name,"date":day,"context":contexts[channel],
                                       "status":"observed","value":value,"reviewed":False}))
    if timezone.localdate()!=today:
        raise InputError("capture crossed local midnight")
    r=archive.append_batch(user.pk,rows,consented=True) if rows else {"added":0,"unchanged":0}
    return {"status":"unreviewed_candidates_only","added":r["added"],"unchanged":r["unchanged"],
            "reviewed_outcomes_added":0,"private_values_exported":False}
