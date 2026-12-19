"""Short-term calendar outlook, scoped to one athlete, without prescribing load."""
from datetime import timedelta
from .models import Competition, Workout


def training_focus(user, profile, today, *, include_titles=False):
    monday = today - timedelta(days=today.weekday())
    next_monday = monday + timedelta(days=7)
    end = next_monday + timedelta(days=6)
    workouts = list(Workout.objects.filter(user=user, date__range=(monday, end))
                    .only("date", "minutes", "completed", "linked_activity", "rpe", "feedback", "actual_minutes"))
    goals = Competition.objects.filter(user=user, date__gte=today)
    def goal(row):
        if row is None:
            return None
        result = {"date": str(row.date), "days_remaining": (row.date-today).days,
                  "priority": row.priority, "discipline": row.discipline,
                  "distance_km": row.distance_km, "elevation_m": row.elevation_m}
        if include_titles:
            result["title"] = row.title
        return result

    def week(start):
        finish = start + timedelta(days=6)
        rows = [w for w in workouts if start <= w.date <= finish]
        due = [w for w in rows if w.date <= today]
        days = []
        for i in range(7):
            day = start + timedelta(days=i)
            sessions = [w for w in rows if w.date == day]
            minutes = sum(w.minutes for w in sessions)
            rest = i in profile.rest_days
            limit = profile.daily_limits.get(str(i))
            warnings = []
            if sessions and rest:
                warnings.append("rest_day")
            if limit is not None and minutes > limit:
                warnings.append("daily_limit")
            days.append({"date": str(day), "sessions": len(sessions), "minutes": minutes,
                         "rest": rest, "limit_minutes": limit, "warnings": warnings})
        return {"start": str(start), "end": str(finish), "planned_sessions": len(rows),
                "planned_minutes": sum(w.minutes for w in rows), "due_sessions": len(due),
                "confirmed_completed": sum(w.completed for w in due),
                "linked_sessions": sum(w.linked_activity_id is not None for w in due),
                "feedback_sessions": sum(w.rpe is not None or bool(w.feedback) or w.actual_minutes is not None for w in due),
                "weekly_target_minutes": int(profile.weekly_hours * 60),
                "days": days}
    return {"today": str(today), "next_goal": goal(goals.first()),
            "main_goal": goal(goals.filter(priority="A").first()),
            "current_week": week(monday), "next_week": week(next_monday),
            "notice": "Semanas de lunes a domingo. La duración es planificada; cumplimiento declarado hasta hoy. Sin sesiones en calendario no demuestra descanso. Los avisos comparan el plan con el perfil, no evalúan la seguridad ni la forma física."}
