"""Bounded aggregate analytics. Never extrapolate missing sensor data."""
from datetime import timedelta
from .metrics import totals
from .heart_rate import hr_metrics
from .calendar import calendar_summary
from .power import DURATIONS

def _between(rows,start,end):
    return [a for a in rows if start<=a.date<=end]

def aggregate(activities,history,hr_history,workouts,start,end):
    activities=_between(activities,start,end)
    workouts=_between(workouts,start,end)
    hr=hr_metrics(activities,hr_history,end,(end-start).days+1)
    adherence=calendar_summary(workouts,activities,end)
    return {
        "start":str(start),"end":str(end),"days":(end-start).days+1,
        **totals(activities,history),
        "trimp_sampled":hr["trimp_sampled"],"hr_coverage_percent":hr["coverage_percent"],
        "hr_sessions_classified":hr["sessions_classified"],
        "hr_sample_seconds":hr["sample_seconds"],
        "planned_minutes":adherence["planned_minutes"],"planned_sessions":adherence["planned_sessions"],
        "confirmed_completed":adherence["confirmed_completed"],"linked_sessions":adherence["linked_sessions"],
        "matched_minutes":adherence["matched_minutes"],"completion_pct":adherence["completion_pct"],
        "reported_duration_sessions":adherence["reported_duration_sessions"],
    }

def best_curve(activities):
    best={}
    for a in activities:
        for duration,value in (a.power_summary or {}).get("best",{}).items():
            if duration not in best or value>best[duration][0]:
                best[duration]=(value,a.date)
    return [{"seconds":n,"watts":best.get(str(n),(None,None))[0],
             "date":str(best[str(n)][1]) if str(n) in best else None}
            for n in DURATIONS]

def advanced_analytics(activities,history,hr_history,workouts,today,days):
    """Use only the last 365 calendar days, including today. First/last weeks may be partial."""
    lower=today-timedelta(days=364)
    start=today-timedelta(days=days-1)
    activities=_between(list(activities),lower,today)
    workouts=_between(list(workouts),lower,today)
    history=list(history)
    hr_history=list(hr_history)
    current=aggregate(activities,history,hr_history,workouts,start,today)
    weeks=[]
    begin=start
    while begin<=today:
        end=min(today,begin+timedelta(days=6-begin.weekday()))
        row=aggregate(activities,history,hr_history,workouts,begin,end)
        row["partial"]=row["days"]!=7
        weeks.append(row)
        begin=end+timedelta(days=1)
    prev_start=start-timedelta(days=days)
    prev_end=start-timedelta(days=1)
    previous=aggregate(activities,history,hr_history,workouts,prev_start,prev_end) if prev_start>=lower else None
    curve=best_curve(_between(activities,start,today))
    previous_curve=best_curve(_between(activities,prev_start,prev_end)) if previous is not None else []
    for i,point in enumerate(curve):
        point["previous_watts"]=previous_curve[i]["watts"] if previous_curve else None
        point["previous_date"]=previous_curve[i]["date"] if previous_curve else None
    return {"current":current,"previous":previous,"weeks":weeks,"curve":curve,
            "history_start":str(lower),
            "notice":"Totales de registros disponibles, no prueba de descanso ni de cobertura histórica completa. TSS y TRIMP muestreado son escalas independientes."}


def recent_overview(activities, history, hr_history, today):
    """Two equal seven-day windows; never combine power and HR load."""
    activities = _between(list(activities), today-timedelta(days=13), today)
    history, hr_history = list(history), list(hr_history)

    def window(start, end):
        records = _between(activities, start, end)
        hr = hr_metrics(records, hr_history, end, (end-start).days+1)
        return {
            "start": str(start), "end": str(end), **totals(records, history),
            "trimp_sampled": hr["trimp_sampled"],
            "hr_coverage_percent": hr["coverage_percent"],
            "hr_sample_seconds": hr["sample_seconds"],
        }

    daily = []
    for i in range(13, -1, -1):
        day = today-timedelta(days=i)
        daily.append(window(day, day))
    return {
        "current": window(today-timedelta(days=6), today),
        "previous": window(today-timedelta(days=13), today-timedelta(days=7)),
        "days": daily,
        "notice": "Sin actividad registrada no significa descanso. Hoy es un día en curso. TSS y TRIMP muestreado son escalas independientes; la cobertura puede variar.",
    }


def observed_records(activities, today):
    """Nested calendar windows, only measured best efforts, no inferred maxima."""
    rows = list(activities)
    windows = []
    for days in (30, 90, 365):
        start = today-timedelta(days=days-1)
        subset = _between(rows, start, today)
        # Stable tie-break: most recent observed date.
        subset.sort(key=lambda a: a.date, reverse=True)
        curve = best_curve(subset)
        windows.append({"days": days, "start": str(start), "end": str(today),
                        "sessions": len(subset),
                        "sessions_with_best": sum(bool((a.power_summary or {}).get("best")) for a in subset),
                        "curve": curve})
    return {"windows": windows,
            "notice": "Mejores medias continuas observadas en los registros disponibles; ventanas solapadas, no récords de por vida ni estimaciones de FTP."}
