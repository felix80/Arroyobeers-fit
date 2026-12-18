"""Decode a single cycling session, retaining summary fields only."""
from datetime import datetime, timezone as utc
from hashlib import sha256
from io import BytesIO
import math
import struct
import fitdecode
from django.utils import timezone
from .power import PowerAccumulator
from .heart_rate import HeartRateAccumulator

MAX_FIT_BYTES = 10 * 1024 * 1024

class FitImportError(ValueError):
    pass

def number(message, key, upper, *, required=False, integer=False, lower=0):
    value = message.get_value(key, fallback=None)
    if value is None and not required:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or not lower <= value <= upper:
        raise FitImportError(f"Campo FIT no válido: {key}")
    return round(value) if integer else value

def decode_activity(raw):
    if not 14 <= len(raw) <= MAX_FIT_BYTES or raw[8:12] != b".FIT":
        raise FitImportError("Archivo FIT no válido o mayor de 10 MB.")
    session = None
    file_type = None
    headers = 0
    power = PowerAccumulator()
    hr = HeartRateAccumulator()
    try:
        with fitdecode.FitReader(BytesIO(raw), check_crc=fitdecode.CrcCheck.RAISE,
                                 error_handling=fitdecode.ErrorHandling.RAISE) as reader:
            for frame in reader:
                if isinstance(frame, fitdecode.FitHeader):
                    headers += 1
                    if headers != 1:
                        raise FitImportError("Solo se admite un archivo FIT individual.")
                if not isinstance(frame, fitdecode.FitDataMessage):
                    continue
                if frame.name == "record":
                    power.add(frame.get_value("timestamp", fallback=None), frame.get_value("power", fallback=None))
                    hr.add(frame.get_value("timestamp",fallback=None),frame.get_value("heart_rate",fallback=None))
                elif frame.name == "event" and frame.get_value("event", fallback=None) == "timer":
                    power.timer(frame.get_value("event_type", fallback=None))
                    hr.timer(frame.get_value("event_type",fallback=None))
                elif frame.name == "file_id":
                    file_type = frame.get_value("type", fallback=None)
                if frame.name == "session":
                    if session is not None:
                        raise FitImportError("Los archivos multisesión no se admiten todavía.")
                    session = frame
    except FitImportError:
        raise
    except (fitdecode.FitError, OSError, EOFError, IndexError, KeyError, TypeError, ValueError, OverflowError, AssertionError, struct.error) as exc:
        raise FitImportError("FIT corrupto o incompatible.") from exc
    if file_type != "activity" or session is None or session.get_value("sport", fallback=None) != "cycling":
        raise FitImportError("Selecciona una actividad de ciclismo, no un entrenamiento planificado.")
    started = session.get_value("start_time", fallback=None)
    if not isinstance(started, datetime):
        raise FitImportError("La actividad no tiene una fecha de inicio válida.")
    if timezone.is_naive(started):
        started = started.replace(tzinfo=utc.utc)
    if started > timezone.now() + timezone.timedelta(minutes=5):
        raise FitImportError("La fecha de inicio está en el futuro.")
    seconds = number(session,"total_timer_time",86400,required=True,lower=1)
    distance = number(session,"total_distance",2000000,required=True)
    return {
        "title":"Rodillo FIT" if session.get_value("sub_sport",fallback=None) in ("indoor_cycling","virtual_activity") else "Ciclismo FIT",
        "date":timezone.localdate(started),
        "started_at":started,
        "duration_seconds":seconds,
        "minutes":max(1,round(seconds/60)),
        "distance_km":round(distance/1000,3),
        "elevation_m":number(session,"total_ascent",50000,integer=True),
        "normalized_power":number(session,"normalized_power",2000,integer=True),
        "avg_power":number(session,"avg_power",2000,integer=True),
        "avg_hr":number(session,"avg_heart_rate",250,integer=True),
        "avg_cadence":number(session,"avg_cadence",250,integer=True),
        "file_digest":sha256(raw).hexdigest(),
        "source":"fit",
        "power_summary":power.summary(),
        "heart_rate_summary":hr.summary(),
    }
