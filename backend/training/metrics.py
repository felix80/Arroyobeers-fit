from datetime import timedelta

def activity_metrics(activity):
    if not activity.ftp_at_activity or not activity.normalized_power:
        return {"if": None, "tss": None}
    intensity = activity.normalized_power / activity.ftp_at_activity
    return {"if": round(intensity, 3), "tss": round((activity.duration_seconds/3600 if activity.duration_seconds is not None else activity.minutes/60)*intensity**2*100, 1)}

def summarize(activities, today):
    activities = [a for a in activities if today-timedelta(days=6)<=a.date<=today]
    loads = [activity_metrics(a)["tss"] for a in activities]
    known = [load for load in loads if load is not None]
    return {"minutes":sum(a.minutes for a in activities),"distance_km":round(sum(a.distance_km for a in activities),1),"elevation_m":sum(a.elevation_m or 0 for a in activities),"activities":len(activities),"tss_known":round(sum(known),1) if known else None,"tss_coverage":len(known),"period_days":7}
