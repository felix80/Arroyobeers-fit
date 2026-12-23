"""Private daily self-reports; no physiological readiness score."""
from datetime import timedelta
from .models import Wellbeing

FIELDS = ("sleep", "legs", "stress", "motivation")
SCALE = {
    "sleep": "1=muy mal, 5=muy bien",
    "legs": "1=muy fatigadas, 5=muy frescas",
    "stress": "1=muy alto, 5=muy bajo",
    "motivation": "1=muy baja, 5=muy alta",
}


def wellbeing_rows(user, today, days=14):
    return [{"date": row.date.isoformat(), **{key: getattr(row, key) for key in FIELDS}}
            for row in Wellbeing.objects.filter(user=user, date__range=(today-timedelta(days=days-1), today))]


def coach_wellbeing(user, today):
    return {
        "scale": SCALE,
        "records": wellbeing_rows(user, today),
        "notice": "Autoinforme opcional, escala ordinal personalizada no validada; null significa no contestado. No combinar en una puntuación fisiológica ni diagnosticar fatiga o recuperación.",
    }

def closed_history(user,today):
    """The same descriptive baseline for daily and weekly coach screens."""
    from cycling_recovery.description import subjective_history
    return subjective_history([{"date":r["date"].isoformat(),**{k:r[k] for k in FIELDS}}
         for r in Wellbeing.objects.filter(user=user,date__range=(today-timedelta(days=28),today-timedelta(days=1))).values("date",*FIELDS)],str(today))


def history_declines(user,today):
    # A full ordinal step in at least two domains is a conservative suggestion
    # trigger, not a physiological threshold. No hard session is inferred.
    return [k for k,v in closed_history(user,today).items()
            if v["metrics"]["change"] is not None and v["metrics"]["change"]<=-1]
