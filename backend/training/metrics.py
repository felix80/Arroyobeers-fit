from datetime import timedelta
from .models import FTPRecord
from .power import DURATIONS

def effective_ftp(activity, history=None):
    if activity.ftp_at_activity is not None:
        return activity.ftp_at_activity
    if history is None:
        return FTPRecord.objects.filter(user_id=activity.user_id,date__lte=activity.date).order_by("-date").values_list("watts",flat=True).first()
    return next((r.watts for r in reversed(history) if r.date <= activity.date),None)

def activity_metrics(activity, history=None):
    ftp = effective_ftp(activity, history)
    if not ftp or activity.normalized_power is None:
        return {"if": None, "tss": None}
    intensity = activity.normalized_power / ftp
    return {"if": round(intensity, 3), "tss": round((activity.duration_seconds/3600 if activity.duration_seconds is not None else activity.minutes/60)*intensity**2*100, 1)}

def totals(activities, history=None):
    loads = [activity_metrics(a, history)["tss"] for a in activities]
    known = [load for load in loads if load is not None]
    return {"minutes":sum(a.minutes for a in activities),"distance_km":round(sum(a.distance_km for a in activities),1),"elevation_m":sum(a.elevation_m or 0 for a in activities),"activities":len(activities),"tss_known":round(sum(known),1) if known else None,"tss_coverage":len(known)}

def summarize(activities, today):
    activities = [a for a in activities if today-timedelta(days=6)<=a.date<=today]
    return {**totals(activities),"period_days":7}

def performance(activities, history, today, days=30):
    """Known-load-only estimates, initialized at zero on first recorded day.
    Never infer FTP retrospectively from the current profile or fill missing samples."""
    history = list(history)
    activities = list(activities)
    begin = today-timedelta(days=days-1)
    period = [a for a in activities if begin<=a.date<=today]
    by_day = {}
    for a in activities:
        by_day.setdefault(a.date,[]).append(a)
    start = min(by_day,default=today)
    atl = ctl = 0.0
    trend = []
    has_known_load = False
    day = min(start,begin)
    while day<=today:
        records = by_day.get(day,[])
        row = totals(records,history)
        has_known_load = has_known_load or row["tss_known"] is not None
        known_load = row["tss_known"] or 0
        tsb = ctl-atl # start-of-day balance
        atl += (known_load-atl)/7
        ctl += (known_load-ctl)/42
        if day>=begin:
            trend.append({"date":day.isoformat(),**row,
                          "atl":round(atl,1) if has_known_load else None,
                          "ctl":round(ctl,1) if has_known_load else None,
                          "tsb":round(tsb,1) if has_known_load else None})
        day+=timedelta(days=1)
    zones = [0]*7
    curve = {}
    sampled = classified = 0
    for a in period:
        p = a.power_summary or {}
        ftp = effective_ftp(a,history)
        sampled += p.get("samples",0)
        if ftp:
            for watts,count in p.get("histogram",{}).items():
                zone = sum(int(watts)*100 > ftp*limit for limit in (55,75,90,105,120,150))
                zones[zone]+=count
                classified+=count
        for duration,value in p.get("best",{}).items():
            curve[duration]=max(curve.get(duration,0),value)
    return {
        "period_days":days, "summary":totals(period,history),
        "week":totals([a for a in period if a.date>=today-timedelta(days=6)],history),
        "month":totals([a for a in period if a.date>=today-timedelta(days=29)],history),
        "trend":trend,
        "load":{"start":start.isoformat() if activities else None,
                "sessions_known":sum(activity_metrics(a,history)["tss"] is not None for a in activities),
                "sessions_total":len(activities),
                "method":"known_load_only_zero_initialized", "tsb":"start_of_day"},
        "power_curve":[{"seconds":n,"watts":curve.get(str(n))} for n in DURATIONS],
        "zones":[{"zone":i+1,"sample_seconds":v if classified else None} for i,v in enumerate(zones)],
        "power_samples":sampled,"classified_samples":classified,
        "ftp_history":[{"date":r.date.isoformat(),"watts":r.watts} for r in history],
        "activities":[{"date":a.date.isoformat(),"id":a.id,"title":a.title,"avg_power":a.avg_power,"avg_hr":a.avg_hr,
                       "normalized_power":a.normalized_power,"effective_ftp":effective_ftp(a,history),
                       **activity_metrics(a,history)} for a in period],
    }
