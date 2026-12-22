"""Metrics over explicitly paired FIT windows, no interpolation.

Normalized-power formula is applied to observed uninterrupted 30-second
windows. A partial selection is never reported as a whole-session load.
"""
from bisect import bisect_left
from collections import Counter, deque
from math import fsum, isfinite
from cycling_analysis.analysis import observed_peaks, DURATIONS

MIN_NP_SECONDS = 600


def valid(value, low, high):
    return type(value) in (int,float) and isfinite(value) and low<=value<=high


def measure(series, windows, *, exact_active=False):
    """The caller supplies qualified, nonoverlapping windows from the FIT audit."""
    records=series["records"]
    ts=[r["timestamp_utc_s"] for r in records]
    if any(type(t) is not int for t in ts) or any(b<=a for a,b in zip(ts,ts[1:])):
        raise ValueError("invalid timestamps")
    seconds=sum(b-a for a,b in windows)
    if seconds>604800 or any(a>=b for a,b in windows) or any(b>c for (a,b),(c,d) in zip(windows,windows[1:])):
        raise ValueError("invalid windows")
    if exact_active and (series["timer_seconds"]!=seconds or not series.get("timer_verified")):
        raise ValueError("unverified active duration")
    power_n=0
    watts=0.
    fourth=0.
    n30=0
    longest=0
    hr=Counter()
    peaks={}
    for a,b in windows:
        # One bounded run-sized array, missing records remain None.
        samples=[None]*(b-a)
        for r in records[bisect_left(ts,a):bisect_left(ts,b)]:
            p,h=r.get("power_w"),r.get("hr_bpm")
            if valid(p,0,3000):
                samples[r["timestamp_utc_s"]-a]=p
                power_n+=1
                watts+=p
            if valid(h,1,300):
                hr[h]+=1
        q=deque()
        running=0.
        run=0
        for p in samples:
            if p is None:
                q.clear()
                running=0.
                run=0
                continue
            run+=1
            longest=max(longest,run)
            q.append(p)
            running+=p
            if len(q)>30:
                running-=q.popleft()
            if len(q)==30:
                fourth+=(running/30)**4
                n30+=1
        for n,result in observed_peaks(samples,DURATIONS).items():
            key=str(n)
            peaks[key]=max(peaks.get(key,0),result["w"])
    np=(fourth/n30)**.25 if n30 and longest>=MIN_NP_SECONDS else None
    hr_n=sum(hr.values())
    return {
        "scope":"exact_active_grid" if exact_active else "qualified_interior",
        "seconds": seconds,
        "power_seconds":power_n,"hr_seconds":hr_n,
        "observed_work_kj":watts/1000 if power_n else None,
        "mean_observed_power_w":watts/power_n if power_n else None,
        "mean_observed_hr_bpm":fsum(v*n for v,n in hr.items())/hr_n if hr_n else None,
        "np_observed_w":np,"np_windows_30s":n30,"longest_contiguous_power_s":longest,
        "power_complete":bool(seconds and seconds==power_n),
        "hr_complete":bool(seconds and seconds==hr_n),
        "power_duration_w":peaks,
        "hr_histogram":[[v,n] for v,n in sorted(hr.items())],
    }


def power_scenario(metric, ftp):
    """Complete selected windows only. No scaling incomplete power to full duration."""
    if (not valid(ftp,40,700) or not metric["power_complete"] or metric["np_observed_w"] is None):
        return None
    intensity=metric["np_observed_w"]/ftp
    return {"if":intensity,"tss":100*metric["seconds"]/3600*intensity**2,
            "exact_active_grid":metric["scope"]=="exact_active_grid"}


def hr_scenario(metric, hrmax):
    """Edwards weighted minutes. Above-reference readings invalidate the scenario."""
    if not valid(hrmax,30,250) or not metric["hr_complete"]:
        return None
    histogram=metric["hr_histogram"]
    if any(h>hrmax for h,_ in histogram):
        return None
    weighted=0
    for h,n in histogram:
        # <50% contributes zero; 50,60,70,80,90% inclusive lower bounds.
        weight=sum(10*h>=i*hrmax for i in range(5,10))
        weighted+=weight*n
    return {"trimp":weighted/60,"exact_active_grid":metric["scope"]=="exact_active_grid"}


def session_rpe(minutes,rpe):
    """Use a recorded session rating and reported actual minutes only."""
    if not valid(minutes,1,1440) or not valid(rpe,0,10):
        return None
    return minutes*rpe
