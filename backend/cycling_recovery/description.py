"""Native describe and window from cycling_recovery engine/store, unchanged.
Decision and prescription are deliberately not imported.
"""
from statistics import median
from datetime import timedelta
from cycling_engine.metrics import InputError,iso_date
from garmin_recovery.wellness import review_trends

def window(as_of):
    today=iso_date(as_of,"as_of")
    return [str(today-timedelta(days=i)) for i in range(28,0,-1)]

def describe(report,as_of,context_reviewed):
    if report is None:return {"status":"no_current_snapshot","signals":[],"metrics":{},"coverage":{}}
    days=window(as_of)
    if report["as_of"]!=as_of or set(report["days"])!=set(days):raise InputError("invalid recovery window")
    trends=review_trends(report,comparable_device_context_reviewed=context_reviewed)
    out={"status":"descriptive_only","signals":[],"metrics":{},"coverage":{},"hrv_trend":{k:v for k,v in trends.items() if k=="status" or "hrv" in k},
        "endpoint_status":{k:v["status"] for k,v in report["sources"].items()}}
    for stream,key in (("hrv","overnight_hrv_ms"),("sleep","sleep_seconds"),("daily","resting_hr_bpm")):
        def vals(ds):
            values=[]
            for d in ds:
                row=report["days"][d].get(stream,{})
                if row.get("status")=="observed":
                    m=row["metrics"]
                    if stream=="sleep" and m.get("provider_window_confirmed") is False:continue
                    if m.get(key) is not None:values.append(m[key])
            return values
        a,b=vals(days[-7:]),vals(days[:-7]);last=vals(days[-1:])
        coverage=len(a)>=5 and len(b)>=14 and bool(last) and context_reviewed
        out["coverage"][stream]={"recent":len(a),"baseline":len(b),"latest_closed_day":bool(last),"comparison_available":coverage}
        out["metrics"][stream]={"recent_median":median(a) if coverage else None,"prior_median":median(b) if coverage else None,
                                 "change":median(a)-median(b) if coverage else None,"unit":{"hrv":"ms","sleep":"s","daily":"bpm"}[stream]}
        if not coverage:out["signals"].append(stream+"_coverage_or_context_missing")
    h=report["days"][days[-1]].get("hrv",{})
    if h.get("status")=="observed" and h["metrics"].get("provider_status") in ("unbalanced","low","poor"):
        out["signals"].append("provider_hrv_status_requires_review")
    return out
