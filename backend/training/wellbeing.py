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
