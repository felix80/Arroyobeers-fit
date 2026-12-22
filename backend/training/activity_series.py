"""Opt-in FIT evidence archive. No derived physiological decisions."""
import gzip
import hashlib
import hmac
import io
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.db import transaction
from garmin_ingest.normalize import decode
from garmin_recovery.metadata import extract_fit_metadata
from garmin_ingest.store import canonical
from .garmin_personal import CONFIG
from .maintenance import private_dir, private_file
from .models import Activity, ActivitySeries

KEY_PATH = CONFIG.parent / "garmin-activity-series.key"
VERSION = 1
MAX_PLAIN = 64 * 1024 * 1024
MAX_STORED = 8 * 1024 * 1024


class SeriesError(ValueError):
    pass


def load_key(*, create=False):
    private_dir(KEY_PATH.parent)
    if create:
        try:
            fd = os.open(KEY_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            pass
        else:
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(os.urandom(32))
                    stream.flush()
                    os.fsync(stream.fileno())
                dirfd = os.open(KEY_PATH.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(dirfd)
                finally:
                    os.close(dirfd)
            except Exception:
                KEY_PATH.unlink(missing_ok=True)
                raise
    path = private_file(KEY_PATH)
    if path.stat().st_size != 32:
        raise SeriesError("invalid archive key")
    key = path.read_bytes()
    if len(key) != 32:
        raise SeriesError("invalid archive key")
    return key


def derived(key, purpose):
    if not isinstance(key, bytes) or len(key) != 32:
        raise SeriesError("invalid archive key")
    return hmac.digest(key, purpose, "sha256")


def aad(owner_id, activity_id, digest):
    return canonical(["activity-series", VERSION, owner_id, activity_id, digest])


def encrypt(body, key, associated):
    plain = canonical(body)
    if len(plain) > MAX_PLAIN:
        raise SeriesError("archive size limit")
    nonce = os.urandom(12)
    encrypted = nonce + AESGCM(derived(key, b"series-encryption-v1")).encrypt(
        nonce, gzip.compress(plain, compresslevel=6, mtime=0), associated)
    if len(encrypted) > MAX_STORED:
        raise SeriesError("archive size limit")
    return encrypted, len(plain)


def decrypt(payload, key, associated, plain_bytes):
    try:
        if not 28 <= len(payload) <= MAX_STORED or not 1 <= plain_bytes <= MAX_PLAIN:
            raise SeriesError("archive size limit")
        packed = AESGCM(derived(key, b"series-encryption-v1")).decrypt(payload[:12], payload[12:], associated)
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
            plain = stream.read(plain_bytes + 1)
        if len(plain) != plain_bytes:
            raise SeriesError("archive length mismatch")
        return json.loads(plain)
    except Exception:
        raise SeriesError("archive invalid or key unavailable") from None


def capture(activity, owner_id, raw, key, zone):
    # Recheck persisted ownership/digest before decoding and before insert.
    current = Activity.objects.filter(pk=activity.pk, user_id=owner_id).first()
    if current is None or not current.garmin_activity_id or current.source != "garmin":
        raise SeriesError("activity not eligible")
    digest = hashlib.sha256(raw).hexdigest()
    if current.file_digest != digest:
        raise SeriesError("source digest mismatch")
    old = ActivitySeries.objects.filter(activity=current).values("version", "source_digest").first()
    if old:
        if old != {"version": VERSION, "source_digest": digest}:
            raise SeriesError("archive conflict")
        return "existing"
    series = decode(raw, zone)
    meta = extract_fit_metadata(raw, owner_id, derived(key, b"sensor-pseudonym-v1"))
    if series["fit_sha256"] != digest or meta["fit_sha256"] != digest:
        raise SeriesError("source digest mismatch")
    # Keep only candidate calibration relevant to load, no mass or RR metadata.
    fields = ("configured_ftp_w", "session_threshold_power_w", "configured_hrmax_bpm",
              "profile_biking_hrmax_bpm", "configured_threshold_hr_bpm")
    body = {"version": VERSION, "series": series,
            "metadata": {"recorded_config": {k: meta["recorded_config"][k] for k in fields},
                         "device_candidates": meta["device_candidates"],
                         "discipline_candidate": meta["discipline_candidate"],
                         "sensor_attribution_confirmed": False,
                         "historical_calibration_confirmed": False}}
    encrypted, plain_bytes = encrypt(body, key, aad(owner_id, current.pk, digest))
    with transaction.atomic():
        current = Activity.objects.select_for_update().get(pk=current.pk, user_id=owner_id,
                                                            file_digest=digest, source="garmin")
        row, created = ActivitySeries.objects.get_or_create(activity=current, defaults={
            "version": VERSION, "source_digest": digest, "payload": encrypted,
            "plain_bytes": plain_bytes, "stored_bytes": len(encrypted)})
        if row.version != VERSION or row.source_digest != digest:
            raise SeriesError("archive conflict")
    return "inserted" if created else "existing"


def read_series(owner_id, activity_id, key):
    row = ActivitySeries.objects.select_related("activity").filter(
        activity_id=activity_id, activity__user_id=owner_id).first()
    if row is None:
        return None
    return read_series_row(row, key)


def read_series_row(row, key):
    """Authenticate an already owner-scoped row; caller supplies the archive key."""
    if row.version != VERSION or row.source_digest != row.activity.file_digest:
        raise SeriesError("archive conflict")
    payload = bytes(row.payload)
    if len(payload) != row.stored_bytes:
        raise SeriesError("archive size mismatch")
    body = decrypt(payload, key, aad(row.activity.user_id, row.activity_id, row.source_digest), row.plain_bytes)
    if body.get("version") != VERSION or body["series"]["fit_sha256"] != row.source_digest:
        raise SeriesError("archive digest mismatch")
    return body


def prepare_key(owner_id, *, create=False):
    # Refuse to create a replacement key while existing evidence is present.
    first = ActivitySeries.objects.filter(activity__user_id=owner_id).order_by("pk").first()
    key = load_key(create=create and not ActivitySeries.objects.exists())
    if first is not None:
        read_series(owner_id, first.activity_id, key)
    return key


def backfill(client, user, key, zone, *, limit=5, offset=0, progress=None):
    if not 1 <= limit <= 20 or offset < 0:
        raise SeriesError("invalid batch")
    # Stable PK order includes successes, allowing resumption past failures.
    eligible = Activity.objects.filter(user=user, source="garmin", garmin_activity_id__isnull=False,
                                      file_digest__isnull=False).exclude(garmin_activity_id="").exclude(file_digest="")
    batch = list(eligible.order_by("pk")[offset:offset + limit])
    counts = {"eligible": eligible.count(), "examined": 0, "inserted": 0, "existing": 0,
              "failed": 0, "stored_bytes": 0}
    for activity in batch:
        counts["examined"] += 1
        try:
            old = ActivitySeries.objects.filter(activity=activity).values("version", "source_digest").first()
            if old:
                if old != {"version": VERSION, "source_digest": activity.file_digest}:
                    raise SeriesError("archive conflict")
                counts["existing"] += 1
            else:
                status = capture(activity, user.pk, client.download(activity.garmin_activity_id), key, zone)
                counts[status] += 1
                if status == "inserted":
                    counts["stored_bytes"] += ActivitySeries.objects.values_list("stored_bytes", flat=True).get(activity=activity)
        except Exception:
            counts["failed"] += 1
        if progress:
            progress(dict(counts))
    counts["next_offset"] = offset + len(batch)
    counts["complete_scan"] = counts["next_offset"] >= counts["eligible"]
    return counts
