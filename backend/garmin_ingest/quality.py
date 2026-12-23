"""Descriptive evidence for FIT quality review. No event repair or interpolation."""
from bisect import bisect_left
from math import floor, isfinite
from .timing import START, STOP

CHANNELS = {"power_w": (0, 3000), "hr_bpm": (1, 300), "cadence_rpm": (0, 300)}


def explicit_review_windows(series):
    """Retain strictly interior windows of independently paired explicit events.

    A malformed event discards its unfinished run. A subsequent explicit start
    can begin a new review candidate. Never qualify these windows as verified
    activity time; this is a narrower statement about available evidence.
    Reject out-of-order events as the temporal topology is then ambiguous.
    """
    t0 = series["start_utc_s"]
    end = t0 + series["elapsed_seconds"]
    events = series["timer_events"]
    ts = [e["timestamp_utc_s"] for e in events]
    if any(type(t) is not int for t in ts) or any(b < a for a, b in zip(ts, ts[1:])):
        return []
    windows = []
    opened = None
    for event in events:
        t, kind = event["timestamp_utc_s"], event["kind"]
        if not t0 <= t <= end:
            opened = None
            continue
        if kind in START:
            opened = t if opened is None else None
        elif kind in STOP:
            if opened is not None and opened < t:
                a, b = max(t0 + 1, opened + 1), min(floor(end) - 1, t - 1)
                if a < b:
                    windows.append((a, b))
            opened = None
        else:
            opened = None
    return windows


def channel_coverage(series, windows):
    """Count observed samples, gaps and invalid values, no zero filling.

    Missing runs include absent records and present records without a valid
    channel. Zero watts and zero cadence are valid observations.
    """
    records = series["records"]
    ts = [r["timestamp_utc_s"] for r in records]
    if any(type(t) is not int for t in ts) or any(b <= a for a, b in zip(ts, ts[1:])):
        raise ValueError("invalid timestamps")
    seconds = sum(b-a for a, b in windows)
    if seconds > 604800 or any(a >= b for a,b in windows) or any(
        b > c for (a,b),(c,d) in zip(windows,windows[1:])
    ):
        raise ValueError("invalid windows")
    result = {}
    for channel, (low, high) in CHANNELS.items():
        observed = zero = invalid = absent_value = runs = longest = 0
        for a,b in windows:
            last = a-1
            for record in records[bisect_left(ts,a):bisect_left(ts,b)]:
                value = record.get(channel)
                if value is None:
                    absent_value += 1
                    continue
                if type(value) not in (int,float) or not isfinite(value) or not low <= value <= high:
                    invalid += 1
                    continue
                gap = record["timestamp_utc_s"]-last-1
                if gap:
                    runs += 1
                    longest = max(longest,gap)
                last = record["timestamp_utc_s"]
                observed += 1
                zero += value == 0
            gap = b-last-1
            if gap:
                runs += 1
                longest = max(longest,gap)
        result[channel] = {"observed":observed,"missing":seconds-observed,"zero_observations":zero,
                           "invalid_values":invalid,"records_without_channel":absent_value,
                           "missing_runs":runs,"longest_missing_run_s":longest,
                           "record_gaps":seconds-observed-invalid-absent_value}
    return result
