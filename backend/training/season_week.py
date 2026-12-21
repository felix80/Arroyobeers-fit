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
        tag,label="before","Semana previa · revisar el volumen"
    elif near and (date.fromisoformat(near["date"])-end).days<=42:
        tag="specific"
        label=course_focus(near)[0]+" · prioridad "+near["priority"]
    else:
        tag,label="base","Continuidad aeróbica"
    return dict(start=str(start),end=str(end),tag=tag,label=label)


def roadmap(today,events):
    start=today+timedelta(days=7-today.weekday())
    return [cycle(start+timedelta(weeks=i),events) for i in range(6)]


def interval_slot(rows):
    # Keep a long ride distinct when another suitable slot is available.
    dates=[date.fromisoformat(r["date"]) for r in rows]
    longest=max(rows,key=lambda r:r["minutes"])
    def rank(row):
        d=date.fromisoformat(row["date"])
        adjacent=sum(abs((d-other).days)==1 for other in dates)
        return adjacent, row is longest and row["minutes"]>=90, d.weekday()>=5, d
    return min((r for r in rows if r["minutes"]>=50),key=rank,default=None)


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
