"""Measured HR samples, no interpolation or raw time series retention."""
from collections import Counter
from datetime import datetime,timedelta
from .models import HRThresholdRecord

class HeartRateAccumulator:
    def __init__(self):
        self.hist=Counter()
        self.last=None
        self.active=True

    def timer(self,event_type):
        if event_type=="start":
            self.active=True
        elif event_type in ("stop","stop_all","stop_disable","stop_disable_all"):
            self.active=False

    def add(self,stamp,hr):
        if not isinstance(stamp,datetime) or (self.last is not None and stamp<=self.last):
            return
        self.last=stamp
        if self.active and type(hr) is int and 1<=hr<=250:
            self.hist[hr]+=1

    def summary(self):
        return {"version":1,"histogram":{str(k):v for k,v in sorted(self.hist.items())},"samples":sum(self.hist.values())}

def hr_metrics(activities,history,today,days=30):
    """Three-zone sampled TRIMP (1/2/3 weighted minutes).
    Only observed seconds and confirmed cycling threshold dates are included.
    Not comparable numerically to TSS; no replacement for missing data.
    """
    history=list(history)
    sampled=classified=0
    timer_seconds=0.0
    zone_seconds=[0,0,0]
    known_sessions=0
    analyzed=[]
    for a in activities:
        if not today-timedelta(days=days-1)<=a.date<=today:
            continue
        summary=a.heart_rate_summary or {}
        seconds=summary.get("samples",0)
        sampled+=seconds
        duration=a.duration_seconds if a.duration_seconds is not None else a.minutes*60
        timer_seconds+=duration
        limits=next((r for r in reversed(history) if r.date<=a.date),None)
        zones=[0,0,0]
        if limits and seconds:
            for bpm,count in summary.get("histogram",{}).items():
                zone=0 if int(bpm)<limits.vt1_bpm else 1 if int(bpm)<limits.vt2_bpm else 2
                zones[zone]+=count
            for i,v in enumerate(zones):
                zone_seconds[i]+=v
                classified+=v
            known_sessions+=1
        analyzed.append({"date":a.date.isoformat(),"sample_seconds":seconds,
                         "timer_seconds":duration,
                         "thresholds":{"vt1_bpm":limits.vt1_bpm,"vt2_bpm":limits.vt2_bpm} if limits else None,
                         "trimp_sampled":round(sum((i+1)*v for i,v in enumerate(zones))/60,2) if limits and seconds else None})
    return {"period_days":days,"sessions":len(analyzed),"sessions_classified":known_sessions,
            "sample_seconds":sampled,"classified_seconds":classified,
            "timer_seconds":timer_seconds,
            "coverage_percent":round(min(100,100*classified/timer_seconds),1) if timer_seconds else None,
            "zones":[{"zone":i+1,"sample_seconds":v if classified else None} for i,v in enumerate(zone_seconds)],
            "trimp_sampled":round(sum((i+1)*v for i,v in enumerate(zone_seconds))/60,2) if classified else None,
            "method":"sampled_three_zone_1_2_3","history":[{"date":r.date.isoformat(),"vt1_bpm":r.vt1_bpm,"vt2_bpm":r.vt2_bpm} for r in history],
            "notice":"TRIMP parcial por minutos muestreados, no extrapolado; requiere umbrales individuales vigentes. No es TSS.",
            "sessions_detail":analyzed}

def user_hr_metrics(user,activities,today,days=30):
    return hr_metrics(activities,HRThresholdRecord.objects.filter(user=user,date__lte=today),today,days)
