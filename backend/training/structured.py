"""Optional weekly templates. Never trust client steps or change calendar dates."""
from datetime import timedelta
from cycling_engine import InputError
from cycling_planner.planner import session
from datetime import date

BLOCKS = {"tempo": (8, 76, 85), "threshold": (5, 95, 100), "vo2": (2, 105, 110)}


def options(snapshot, today):
    profile = snapshot["profile"] or {}
    end = today + timedelta(days=13-today.weekday())
    choices = {"easy": "Resistencia", "deload": "Descarga"}
    references = {}
    for key, channel in (("ftp_history","power"), ("hr_history","hr")):
        row = max(snapshot[key], key=lambda x:x["date"], default=None)
        if row and profile.get("has_"+channel) and (end-date.fromisoformat(row["date"])).days<=180:
            references[channel]={k:v for k,v in row.items() if k!="user_id"}
    if "power" in references:
        choices.update(tempo="Tempo", threshold="Umbral", vo2="VO₂max")
    return {"choices":choices,"references":references}


def structure(snapshot, today, review, basis, rows):
    config=review.get("structure")
    if "structure" not in review:
        return rows
    if not isinstance(config,dict) or set(config)!={"mode","kind","confirmed"} or config["confirmed"] is not True:
        raise InputError("Confirma el equipo, la referencia y el esfuerzo")
    available=options(snapshot,today)
    mode,kind=config["mode"],config["kind"]
    if not isinstance(mode,str) or not isinstance(kind,str) or mode not in available["references"] or kind not in available["choices"]:
        raise InputError("Referencia no disponible")
    ref=available["references"][mode]
    focus=basis["focus"]
    hard=kind in BLOCKS
    if hard and (mode!="power" or review["action"]!="preview_draft" or focus in ("competition_review","post_event_review","taper_review")
                 or basis["budget"]["existing_minutes"] or min(snapshot["wellbeing"][k] for k in ("sleep","legs","motivation","stress"))<4):
        raise InputError("Selecciona resistencia o descarga")
    candidates=[r for r in rows if r["minutes"]>=50]
    if hard and not candidates:
        raise InputError("Falta una sesión de 50 minutos")
    selected=max(candidates,key=lambda r:r["minutes"]) if hard else None
    race=min((e for e in snapshot["competitions"] if e["date"]>=rows[0]["date"] and e["priority"]=="A"),key=lambda e:e["date"],default=None)
    out=[]
    for row in rows:
        minutes=row["minutes"]
        recovery=kind=="deload" or focus=="post_event_review"
        if kind=="deload":minutes=max(20,minutes*3//4)
        target={"mode":"power" if mode=="power" else "rpe_open","ftp_w":ref.get("watts")}
        item=session(date.fromisoformat(row["date"]),minutes,"recovery" if recovery else "endurance",target)
        if mode=="hr":
            ceiling=ref["vt1_bpm"]-1
            if ceiling<=30:raise InputError("Umbral no utilizable")
            item["steps"][1].update(target="heart_rate",low=30,high=ceiling)
            item["description"]+=f" Mantén el pulso por debajo de {ceiling+1} ppm. 30 ppm es el mínimo técnico del archivo."
        if row is selected:
            duration,lo,hi=BLOCKS[kind]
            watts=ref["watts"]
            warm,main,cool=item["steps"]
            steps=[warm]
            for _ in range(2):
                steps.extend([dict(main,seconds=duration*60,intensity="interval",low=round(watts*lo/100),high=round(watts*hi/100)),
                              dict(cool,seconds=240,intensity="recovery")])
            steps.extend([dict(main,seconds=(minutes-28-2*duration)*60),cool])
            item.update(title=available["choices"][kind],steps=steps,
                        description=f"Dos intervalos de {duration} min con 4 min suaves tras cada uno. Revisa la intensidad antes de aceptar. No persigas los vatios si te encuentras mal.")
        if race:
            item["description"]+=f" Objetivo {race['discipline']} del {race['date']} · {race['distance_km'] or '—'} km · {race['elevation_m'] or '—'} m."
        out.append(item)
    basis.update(target_mode=mode,template=kind)
    return out
