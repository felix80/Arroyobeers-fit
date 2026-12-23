"""Offline inspection of archived candidates. Never infers source or calibration."""
from collections import Counter
import re
from django.db import transaction
from .activity_series import read_series
from .models import ActivitySeries, DeviceCandidateIdentity

FIELDS = {"power": "power_w", "hr": "hr_bpm"}
TYPES = {"power": {"power_meter", "trainer", "unknown"}, "hr": {"chest", "optical", "unknown"}}
QUALIFIED = {"exact", "reconciled_integer_grid"}
DIGEST = re.compile(r"[0-9a-f]{64}")
DISCIPLINES = {"indoor", "road", "mtb_other", "gravel", "other"}


class DeviceAuditError(ValueError):
    pass


def alias(channel, candidate):
    if channel not in FIELDS or not isinstance(candidate, str) or not DIGEST.fullmatch(candidate):
        raise DeviceAuditError("invalid candidate")
    return ("P-" if channel == "power" else "H-") + candidate[:16]


def inspect(body):
    series = body["series"]
    metadata = body["metadata"]
    timing = series["timer_grid"]["status"]
    if timing not in QUALIFIED | {"review_required"}:
        raise DeviceAuditError("unknown timing status")
    discipline = metadata["discipline_candidate"]
    if discipline not in DISCIPLINES:
        raise DeviceAuditError("unknown discipline")
    counts = Counter()
    active = Counter()
    intervals = series["timer_grid"]["intervals"] if timing in QUALIFIED else []
    index = 0
    for record in series["records"]:
        t = record["timestamp_utc_s"]
        while index < len(intervals) and t >= intervals[index]["end_utc_s"]:
            index += 1
        inside = index < len(intervals) and intervals[index]["start_utc_s"] <= t < intervals[index]["end_utc_s"]
        for k, field in FIELDS.items():
            if record.get(field) is not None:
                counts[k] += 1
                if inside:
                    active[k] += 1
    channels = {}
    for k in FIELDS:
        info = metadata["device_candidates"][k]
        candidates = sorted(set(info["candidates"]))
        for candidate in candidates:
            alias(k, candidate)
        unidentified = info["unidentified_messages"]
        if type(unidentified) is not int or unidentified < 0:
            raise DeviceAuditError("invalid unidentified count")
        expected = ("multiple_candidates" if len(candidates) > 1 else
                    "single_candidate" if len(candidates) == 1 and not unidentified else
                    "ambiguous_or_missing")
        if info["status"] != expected:
            raise DeviceAuditError("candidate status conflict")
        channels[k] = {"candidates": candidates, "status": expected, "samples": counts[k],
                       "active_samples": active[k]}
    return timing, discipline, channels


def scan(user, key, *, review_date=None):
    rows = ActivitySeries.objects.filter(activity__user=user).order_by("activity_id")
    report = {"archived": rows.count(), "verified": 0, "failed": 0, "channels": {},
              "review_date": review_date.isoformat() if review_date else None,
              "review_sessions": [], "sample_source_confirmed": False,
              "cross_sensor_agreement_measured": False, "correction_applied": False,
              "historical_calibration_confirmed": False, "private_samples_exported": False}
    totals = {k: Counter() for k in FIELDS}
    candidates = {k: {} for k in FIELDS}
    reviewed = {}
    registrations = {(r.channel, r.candidate): r for r in DeviceCandidateIdentity.objects.filter(user=user)}
    alias_map = {}
    for pk, day in rows.values_list("activity_id", "activity__date").iterator():
        try:
            body = read_series(user.pk, pk, key)
            timing, discipline, channels = inspect(body)
        except Exception:
            report["failed"] += 1
            continue
        report["verified"] += 1
        entry = {"discipline_candidate": discipline, "timing": timing, "channels": {}}
        for k, info in channels.items():
            t = totals[k]
            t[info["status"]] += 1
            if info["samples"]:
                t["with_channel"] += 1
                t["with_channel_" + info["status"]] += 1
            if info["active_samples"]:
                t["with_qualified_active_channel"] += 1
            names = []
            for token in info["candidates"]:
                name = alias(k, token)
                if name in alias_map and alias_map[name] != (k, token):
                    raise DeviceAuditError("candidate alias collision")
                alias_map[name] = (k, token)
                names.append(name)
                c = candidates[k].setdefault(token, Counter())
                c["metadata_activities"] += 1
                if info["samples"]:
                    c["metadata_and_channel_activities"] += 1
                if info["status"] == "single_candidate" and info["samples"]:
                    c["single_candidate_with_channel"] += 1
                    if info["active_samples"]:
                        c["single_candidate_qualified_activities"] += 1
                        c["qualified_active_samples_with_candidate"] += info["active_samples"]
                        c["discipline_" + discipline] += 1
                    if review_date == day:
                        reviewed[name] = (k, token)
            entry["channels"][k] = {"candidates": names, "status": info["status"],
                                     "channel_present": bool(info["samples"]),
                                     "qualified_active_channel_present": bool(info["active_samples"])}
        if review_date == day:
            report["review_sessions"].append(entry)
    for k in FIELDS:
        report["channels"][k] = {"counts": dict(totals[k]), "candidates": []}
        for token, stats in sorted(candidates[k].items()):
            registration = registrations.get((k, token))
            item = {"alias": alias(k, token), **dict(stats),
                    "identity_status": "owner_confirmed" if registration else "not_reviewed"}
            if registration:
                item["device_type"] = registration.device_type
                # Personal labels stay local; no automatic reporting of them.
            report["channels"][k]["candidates"].append(item)
    return report, reviewed


def register(user, reviewed, name, label, device_type, evidence_date):
    if name not in reviewed or evidence_date is None:
        raise DeviceAuditError("date has no eligible single candidate")
    channel, candidate = reviewed[name]
    if device_type not in TYPES[channel] or not isinstance(label, str):
        raise DeviceAuditError("invalid device type")
    label = label.strip()
    if not 1 <= len(label) <= 80 or not label.isprintable():
        raise DeviceAuditError("invalid label")
    with transaction.atomic():
        row, created = DeviceCandidateIdentity.objects.get_or_create(
            user=user, channel=channel, candidate=candidate,
            defaults={"label": label, "device_type": device_type, "evidence_date": evidence_date})
        if not created and (row.label != label or row.device_type != device_type):
            raise DeviceAuditError("identity conflict; no automatic overwrite")
    return "registered" if created else "existing"
