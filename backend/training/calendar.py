"""Calendar reporting, distinguishing recorded activity from adherence."""
def calendar_summary(workouts,activities,today):
    due=[w for w in workouts if w.date<=today]
    done=[w for w in due if w.completed]
    linked=[w for w in due if w.linked_activity_id]
    linked_ids={w.linked_activity_id for w in linked}
    declared=[w for w in due if not w.linked_activity_id and w.actual_minutes is not None]
    minutes=sum(w.linked_activity.minutes for w in linked)+sum(w.actual_minutes for w in declared)
    recorded=[a for a in activities if a.date<=today]
    return {"planned_sessions":len(workouts),"planned_minutes":sum(w.minutes for w in workouts),
            "due_sessions":len(due),"due_minutes":sum(w.minutes for w in due),
            "confirmed_completed":len(done),"linked_sessions":len(linked),
            "matched_minutes":minutes if linked or declared else None,
            "reported_duration_sessions":len(linked)+len(declared),
            "recorded_minutes":sum(a.minutes for a in recorded),
            "unlinked_recorded_minutes":sum(a.minutes for a in recorded if a.pk not in linked_ids),
            "completion_pct":round(100*len(done)/len(due),1) if due else None,
            "notice":"Cumplimiento declarado; no mide fidelidad de intensidad. Los minutos vinculados tienen prioridad sobre duración declarada; no se suman dos veces. Sin registro no equivale a sesión omitida."}
