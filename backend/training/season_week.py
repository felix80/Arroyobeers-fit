"""Calendar-based coaching cues. Never add minutes, watts or workouts."""
from datetime import date,timedelta


def course_focus(event):
    km=event.get("distance_km") or 0
    ascent=event.get("elevation_m") or 0
    climb=bool(km and ascent/km>=15)
    if event["discipline"] in ("mtb","mtb_other"):
        return ("MTB en subida","Practica la tracción en subidas conocidas, sin forzar el desarrollo.") if climb else (
            "Técnica MTB","Practica trazadas y cambios de marcha en un tramo conocido.")
    if climb:
        return "Subidas regulares","Mantén el esfuerzo estable al cambiar de pendiente."
    if km>=100:
        return "Fondo en carretera","Ensaya la posición y la alimentación de la marcha."
    return "Ritmo estable","Evita acelerones al cambiar de terreno."


def cycle(start,events):
    # These horizons organize the review, not hard physiological thresholds.
    end=start+timedelta(days=6)
    ordered=sorted(events,key=lambda e:(e["date"],e["priority"]))
    near=next((e for e in ordered if e["date"]>=str(start) and e["priority"] in ("A","B")),None)
    current=[e for e in ordered if str(start)<=e["date"]<=str(end)]
    previous=any(str(start-timedelta(days=7))<=e["date"]<str(start) for e in ordered)
    if current:
        tag="race"
        label="Competición · "+", ".join(e["priority"]+" "+e["date"] for e in current)
    elif previous:
        tag,label="return","Recuperación tras la prueba"
    elif any(str(end)<e["date"]<=str(end+timedelta(days=7)) for e in ordered):
        upcoming=[e for e in ordered if str(end)<e["date"]<=str(end+timedelta(days=7))]
        priority=min((e["priority"] for e in upcoming),key=lambda p:("A","B","C","unknown").index(p))
        tag,label="before","Semana previa · prioridad "+priority+" · revisar el volumen"
    elif near and (date.fromisoformat(near["date"])-end).days<=42:
        tag="specific"
        label=course_focus(near)[0]+" · prioridad "+near["priority"]
    else:
        tag,label="base","Continuidad aeróbica"
    return dict(start=str(start),end=str(end),tag=tag,label=label)


def roadmap(today,events):
    start=today+timedelta(days=7-today.weekday())
    return [cycle(start+timedelta(weeks=i),events) for i in range(6)]


def interval_slot(rows,min_minutes=50):
    # Keep a long ride distinct when another suitable slot is available.
    dates=[date.fromisoformat(r["date"]) for r in rows]
    longest=max(rows,key=lambda r:r["minutes"])
    long_dates={date.fromisoformat(r["date"]) for r in rows if r["minutes"]>=90}
    def rank(row):
        d=date.fromisoformat(row["date"])
        adjacent=sum(abs((d-other).days)==1 for other in dates)
        return adjacent, row is longest and row["minutes"]>=90, d.weekday()>=5, d
    # Do not place an interval session adjacent to another long session.
    return min((r for r in rows if r["minutes"]>=min_minutes and not (r is longest and r["minutes"]>=90) and not any(
        abs((date.fromisoformat(r["date"])-d).days)==1 for d in long_dates)),key=rank,default=None)


def easy_roles(item,main_day,index,profile,race,specific):
    if main_day:
        if race and specific:
            title,detail=course_focus(race)
            item["description"]=title+". "+detail
        return
    trainer=profile.get("has_trainer") and date.fromisoformat(item["date"]).weekday()<5
    label="Rodillo" if trainer else "Rodaje"
    item["description"]=label+(" · pedaleo fluido, sin tirones." if index%2==0 else
        " · ritmo uniforme. Comprueba que puedes conversar también al final.")
    # Keep the original three-step FIT contract for daily reductions.
    step=item["steps"][1]
    if step["target"]=="power" and index%2==0:
        step["high"]=(step["low"]+step["high"])//2


def season_projection(today, competitions, planning, observations, booked):
    """Illustrative distribution only. Never feed projected sessions into history."""
    from cycling_planner.planner import MAX_DAYS, MAX_SESSION, allocate_days, events, outline
    start=today+timedelta(days=7-today.weekday())
    races=events(planning["events"])
    horizon=max([6]+[(e["date"]-start).days//7+2 for e in races])
    weeks=outline(today,start,races,min(52,horizon))["weeks"]
    availability=planning["availability"]
    from cycling_planner.periodization import observed_closed_weeks
    totals=[(w["minutes"],w["activity_days"],w["longest_minutes"]) for w in observed_closed_weeks(today,observations)]
    ceiling=min(availability["weekly_minutes"] or 0,*(t[0] for t in totals))
    slots=min(MAX_DAYS,*(t[1] for t in totals))
    longest=min(MAX_SESSION,max(t[2] for t in totals))
    result=[]
    block_weeks=0
    prior_tag=None
    for w in weeks:
        monday=date.fromisoformat(w["week_start"])
        row=cycle(monday,competitions)
        focus=w["focus"]
        if focus=="taper_review" and row["tag"]!="before":
            row.update(tag="taper",label="Aproximación a la prueba A")
        elif focus=="development_review" and row["tag"]=="base":
            row.update(tag="development",label="Desarrollo · regularidad y técnica")
        occupied=any(monday<=d<monday+timedelta(days=7) for d in booked)
        if occupied:
            detail="Hay sesiones en el calendario. Revisa lo ya planificado."
        elif row["tag"] in ("before","race","return","taper"):
            detail="Revisa el tiempo de competición y la recuperación antes de asignar minutos."
        else:
            days=allocate_days(monday,availability["daily_minutes"],longest,set(),set(),slots,ceiling)
            names=("Lu","Ma","Mi","Ju","Vi","Sá","Do")
            # Mirror the cap on recovery following a long ride.
            for d in sorted(days):
                if days.get(d-timedelta(days=1),0)>=90:
                    days[d]=min(days[d],45)
            detail=(" · ".join(f"{names[d.weekday()]} {m}" for d,m in sorted(days.items()))
                    +f" · {sum(days.values())} min en total" if days else
                    "Revisa la disponibilidad y los registros de las dos últimas semanas completas.")
        if row["tag"]!=prior_tag or row["tag"] in ("before","race","return","taper"):
            block_weeks=0
        block_weeks+=1
        checkpoint=block_weeks%3==0 and row["tag"] in ("base","development","specific")
        if checkpoint:
            detail+=" · Punto de revisión: valorar continuidad o descarga, no aumentar automáticamente."
        principal=next((e for e in races if e["id"]==w["next_primary_event_id"]),None)
        result.append(dict(row,detail=detail,review_checkpoint=checkpoint,block_week=block_weeks,
                           next_primary_date=str(principal["date"]) if principal else None))
        prior_tag=row["tag"]
    return result
