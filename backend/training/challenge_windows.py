"""Single-activity timed challenge score. No interpolation or sensor equivalence."""
from bisect import bisect_left
from decimal import Decimal
from cycling_analysis.analysis import observed_peaks
from cycling_observed.observed import candidates
from .archived_timing import inspect_timing
from .activity_series import load_key, read_series
from .models import ActivitySeries

MAX_PLAIN = 16 * 1024 * 1024


def best_score(series, date, metric, duration):
    if metric not in ("pedal_time","power_time") or type(duration) is not int or not 5<=duration<=3600:
        return None
    t=inspect_timing(series)
    if (t["quality"]!="qualified_observed_windows" or not t["cached_grid_agrees"]
        or not t["local_date_agrees"] or t["cross_local_date"] or series["local_date"]!=date.isoformat()):
        return None
    intervals,_,_,_=candidates(series)
    records=series["records"]
    ts=[r["timestamp_utc_s"] for r in records]
    field, upper=("cadence_rpm",300) if metric=="pedal_time" else ("power_w",3000)
    best=None
    for a,b in intervals:
        if b-a<duration:continue
        samples=[None]*(b-a)
        for r in records[bisect_left(ts,a):bisect_left(ts,b)]:
            v=r.get(field)
            if type(v) in (int,float) and 0<=v<=upper:
                samples[r["timestamp_utc_s"]-a]=v
        peak=observed_peaks(samples,(duration,)).get(duration)
        if peak is not None:
            value=peak["w"]*duration/60 if metric=="pedal_time" else peak["w"]
            best=value if best is None else max(best,value)
    return Decimal(str(best)).quantize(Decimal("0.0001")) if best is not None and best>0 else None


def calculate(activity,metric,duration):
    # Limit memory and CPU on the Raspberry; do not download on demand.
    if not activity.file_digest or not ActivitySeries.objects.filter(
        activity=activity,source_digest=activity.file_digest,plain_bytes__lte=MAX_PLAIN).exists():
        return None
    try:
        # Owner/digest authenticated by the private series reader.
        body=read_series(activity.user_id,activity.pk,load_key())
        if body is None:return None
        return best_score(body["series"],activity.date,metric,duration)
    except (ValueError,TypeError,KeyError,OSError,OverflowError):
        return None
