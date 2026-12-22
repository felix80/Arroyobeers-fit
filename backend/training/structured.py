"""Optional weekly templates. Never trust client steps or change calendar dates."""
from datetime import timedelta
from cycling_engine import InputError
from cycling_planner.planner import session
from datetime import date
from .season_week import roadmap, interval_slot, easy_roles
from cycling_planner.periodization import LONG_MINUTES, MINUTES_AFTER_LONG

BLOCKS = {"tempo": (8, 76, 85), "threshold": (5, 95, 100), "vo2": (2, 105, 110)}


def options(snapshot, today):
    profile = snapshot["profile"] or {}
    end = today + timedelta(days=13-today.weekday())
    choices = {"easy": "Resistencia", "deload": "Descarga"}
    references = {}
    for key, channel in (("ftp_history","power"), ("hr_history","hr")):
        row = max(snapshot[key], key=lambda x:x["date"], default=None)
        if row and profile.get("has_"+channel) and date.fromisoformat(row["date"])<=today and (end-date.fromisoformat(row["date"])).days<=180:
            references[channel]={k:v for k,v in row.items() if k!="user_id"}
    if "power" in references:
        choices.update(tempo="Tempo", threshold="Umbral", vo2="VO₂max")
    elif profile.get("has_power") is True and type(profile.get("ftp")) is int and 40<=profile["ftp"]<=700:
        references["power"]={"watts":profile["ftp"],"source":"profile","date":None}
    preference=profile.get("intensity_preference")
    mode={"power":"power","heart_rate":"hr"}.get(preference)
    reason="Esfuerzo libre según tu preferencia." if preference=="rpe" else "Sin preferencia de intensidad. Puedes elegir un sensor disponible."
    selected="open"
    if profile.get("experience")=="beginner":
        choices={k:v for k,v in choices.items() if k not in BLOCKS}
    if mode:
        label="potencia" if mode=="power" else "pulso"
        if mode in references:
            selected=mode+"/easy"
            reason=f"Resistencia por {label} según tu perfil. La descarga solo se aplica si la eliges."
        elif not profile.get("has_"+mode):
            reason=f"Activa el sensor de {label} en tu perfil si lo utilizas."
        else:
            name="un FTP histórico" if mode=="power" else "umbrales históricos de pulso"
            reason=f"Falta {name} con fecha válida hasta el domingo propuesto (máximo 180 días). Se mantiene el esfuerzo libre."
    if references.get("power",{}).get("source")=="profile":
        reason+=f" FTP del perfil · {profile['ftp']} W. Confirma su vigencia para esta semana. Para intervalos se requiere un FTP histórico vigente."
    return {"choices":choices,"references":references,"suggested":selected,"reason":reason}


def structure(snapshot, today, review, basis, rows, user=None):
    config=review.get("structure",{"mode":"open","kind":"easy","confirmed":True})
    if not isinstance(config,dict) or set(config)!={"mode","kind","confirmed"} or config["confirmed"] is not True:
        raise InputError("Confirma el equipo, la referencia y el esfuerzo")
    available=options(snapshot,today)
    mode,kind=config["mode"],config["kind"]
    if (not isinstance(mode,str) or not isinstance(kind,str) or kind not in available["choices"]
            or (mode=="open" and kind not in ("easy","deload"))
            or (mode!="open" and mode not in available["references"])):
        raise InputError("Referencia no disponible")
    ref=available["references"].get(mode,{})
    focus=basis["focus"]
    hard=kind in BLOCKS
    if hard and (mode!="power" or review["action"]!="preview_draft" or focus in ("competition_review","post_event_review","taper_review")
                 or basis["budget"]["existing_minutes"] or min((snapshot.get("wellbeing") or {}).get(k) or 0 for k in ("sleep","legs","motivation","stress"))<4
                 or (user is not None and _subjective_decline(user,today))):
        raise InputError("Selecciona resistencia o descarga")
    selected=interval_slot(rows) if hard else None
    if hard and selected is None:
        raise InputError("Falta una sesión de 50 minutos separada de las salidas largas")
    race=upcoming(snapshot,today)
    phase=roadmap(today,snapshot["competitions"])[0]
    out=[]
    original=sum(r["minutes"] for r in rows)
    longest=max(rows,key=lambda r:r["minutes"])
    capped=False
    easy_index=0
    for index,row in enumerate(rows):
        minutes=row["minutes"]
        recovery=kind=="deload" or focus=="post_event_review"
        previous=rows[index-1] if index else None
        consecutive=previous and date.fromisoformat(row["date"])-date.fromisoformat(previous["date"])==timedelta(days=1)
        after_load=bool(consecutive and row is not selected and
                        (previous is selected or previous["minutes"]>=LONG_MINUTES))
        recovery=recovery or after_load
        if kind=="deload":minutes=max(20,minutes*3//4)
        if recovery and minutes>MINUTES_AFTER_LONG:
            minutes=MINUTES_AFTER_LONG
            capped=True
        target={"mode":"power" if mode=="power" else "rpe_open","ftp_w":ref.get("watts")}
        item=session(date.fromisoformat(row["date"]),minutes,"recovery" if recovery else "endurance",target)
        item["description"]=("Día suave tras la sesión anterior." if after_load else
            "Recuperación tras la competición." if focus=="post_event_review" else
            "Descarga elegida al preparar la semana." if recovery else
            "Salida principal a ritmo de conversación." if row is longest else "Rodaje cómodo y regular.")
        if mode=="hr":
            ceiling=ref["vt1_bpm"]-1
            if ceiling<=30:raise InputError("Umbral no utilizable")
            item["steps"][1].update(target="heart_rate",low=30,high=ceiling)
            item["description"]+=" Mantén el pulso por debajo del primer umbral."
        if row is selected:
            duration,lo,hi=BLOCKS[kind]
            watts=ref["watts"]
            warm,main,cool=item["steps"]
            steps=[warm]
            # Same total minutes. Fragment the work in foundation and for MTB.
            repeats=2
            if focus=="aerobic_foundation_review" or (race and race["discipline"]=="mtb"):
                repeats=4
                duration//=2
            evidence=interval_evidence(user,today,kind,watts) if user else None
            full=bool(evidence and evidence["total_seconds"]>=repeats*duration*60
                      and evidence["longest_seconds"]>=duration*60)
            if not full:repeats//=2
            if evidence:
                duration=min(duration,evidence["longest_seconds"]//60)
                if duration<1:raise InputError("Duración comparable insuficiente")
                repeats=min(repeats,evidence["total_seconds"]//(duration*60))
            pause=4 if repeats<=2 else 2
            for _ in range(repeats):
                steps.extend([dict(main,seconds=duration*60,intensity="interval",low=round(watts*lo/100),high=round(watts*hi/100)),
                              dict(cool,seconds=pause*60,intensity="recovery")])
            remainder=minutes-20-repeats*(duration+pause)
            if remainder<0:raise InputError("Los intervalos no caben en la sesión")
            if remainder:steps.append(dict(main,seconds=remainder*60))
            steps.append(cool)
            item.update(title=available["choices"][kind],steps=steps,
                        description=f"{repeats} bloque(s) de {duration} min con {pause} min suaves tras cada uno. Revisa la intensidad antes de aceptar. No persigas los vatios si te encuentras mal.")
            item["description"]+=(" No supera la dosis de intervalos de una plantilla anterior enlazada y valorada. No mide el cumplimiento real de intensidad." if evidence else " Plantilla inicial reducida; no se ha verificado una dosis anterior comparable.")
        if row is not selected and not recovery:
            easy_roles(item,row is longest,easy_index,snapshot["profile"],race,phase["tag"]=="specific")
            easy_index+=1
        if race and row is longest and not recovery and race["date"]>=row["date"]:
            if phase["tag"]=="specific" and (race.get("distance_km") or 0)>=100:
                item["description"]+=" Ensaya la alimentación prevista para la prueba."
            item["description"]+=f" Objetivo {race['discipline']} del {race['date']} · {race['distance_km'] or '—'} km · {race['elevation_m'] or '—'} m."
        out.append(item)
    total=sum(r["minutes"] for r in out)
    reason=("Descarga seleccionada. Se reduce cada sesión un 25 % con redondeo hacia abajo y mínimo de 20 min." if kind=="deload" else
            "Recuperación por competición reciente." if focus=="post_event_review" else
            "Una sesión de intervalos y el resto de intensidad suave." if hard else
            "Resistencia suave. Se reserva recuperación después de cualquier salida prevista de al menos 90 min si entrenas al día siguiente.")
    if capped:
        reason+=" Se limita la recuperación a 45 min por sesión y no se redistribuye el tiempo restante."
    budget=basis.get("budget") or {}
    if "baseline_minutes" in budget:
        weekly=round(float((snapshot.get("profile") or {}).get("weekly_hours",0))*60)
        reason+=f" Disponibilidad · {weekly} min. Menor volumen de las semanas cerradas revisadas · {budget['baseline_minutes']} min."
    if ref.get("source")=="profile":
        reason+=f" FTP del perfil · {ref['watts']} W, solo para este borrador."
    if hard:
        reason+=f" Intervalos el {selected['date']}. Se prioriza separar los esfuerzos y conservar la salida larga."
    if budget.get("cap_minutes") is not None:
        unused=budget["cap_minutes"]-total-budget.get("existing_minutes",0)-budget.get("race_minutes",0)
        if unused>0:
            reason+=f" Quedan {unused} min sin asignar. El límite es un máximo, no una cuota."
    basis.update(week_focus=phase["label"],target_mode="rpe_open" if mode=="open" else mode,template=kind,original_minutes=original,explanation=reason,
                 planned_minutes=total)
    return out


def upcoming(snapshot,today):
    start=today+timedelta(days=7-today.weekday())
    return min((e for e in snapshot["competitions"] if e["date"]>=str(start) and e["priority"] in ("A","B")),
               key=lambda e:(e["date"],e["priority"]),default=None)


def weekly_context(user, today):
    from .garmin_wellness import recovery_status
    from .models import Workout
    from statistics import median
    state = recovery_status(user,today)
    notes = []
    if state["status"]=="observations":
        for key,label,scale in [("sleep_seconds","Sueño (h)",3600),("overnight_hrv_ms","VFC nocturna (ms)",1),("resting_hr_bpm","FC en reposo (ppm)",1)]:
            recent=state.get("recent",[])
            last=recent[-1].get(key) if recent else None
            if last is not None:
                notes.append(f"{label} · {recent[-1]['date']} · {last/scale:.1f} (observado por Garmin)")
        if notes:
            notes.append("Compara fechas y contexto en Revisión diaria. Estos valores no autorizan un aumento de intensidad.")
    from .wellbeing import history_declines
    declines=history_declines(user,today)
    if len(declines)>=2:
        notes.append("Dos o más sensaciones han bajado al menos un punto respecto a su mediana anterior. Revisa recuperación y carga; no es una medición de fatiga.")
    history = Workout.objects.filter(user=user,date__gte=today-timedelta(days=28),date__lt=today,
        completed=True,linked_activity__user=user,rpe__isnull=False)
    ratings = list(history.values_list("rpe",flat=True))
    if ratings:
        notes.append(f"Últimos 28 días · {len(ratings)} sesiones enlazadas con esfuerzo registrado · mediana {median(ratings):g}/10.")
    return notes


def interval_evidence(user,today,kind,watts=None):
    """Prior *planned* dose with linked activity and feedback; no interval compliance claim."""
    from .models import Workout
    from .workout_fit import validate_steps
    from rest_framework.exceptions import ValidationError
    title={"tempo":"Tempo","threshold":"Umbral","vo2":"VO₂max"}.get(kind)
    if not title:return None
    last=Workout.objects.filter(user=user,title=title,date__gte=today-timedelta(days=28),
                                date__lt=today).select_related("linked_activity").order_by("-date","-pk").first()
    if not last or not last.completed or not last.linked_activity_id or not last.rpe or not 1<=last.rpe<=7:
        return None
    a=last.linked_activity
    observed=a.duration_seconds if a.duration_seconds is not None else a.minutes*60
    if a.user_id!=user.pk or a.date!=last.date or observed<last.minutes*60 or a.source=="demo":
        return None
    try:steps=validate_steps(last.steps,last.minutes,allow_empty=False)
    except ValidationError:return None
    intervals=[s for s in steps if s["intensity"]=="interval"]
    if not intervals or any(s["target"]!="power" or s["seconds"]<60 for s in intervals):
        return None
    if watts is not None:
        _,lo,hi=BLOCKS[kind]
        if any(s["low"]!=round(watts*lo/100) or s["high"]!=round(watts*hi/100) for s in intervals):
            return None
    return {"total_seconds":sum(s["seconds"] for s in intervals),
            "longest_seconds":max(s["seconds"] for s in intervals)}


def progression(user,today,kind,watts=None):
    return interval_evidence(user,today,kind,watts) is not None


def _subjective_decline(user,today):
    from .wellbeing import history_declines
    return len(history_declines(user,today))>=2


def recommend(user, snapshot, today, planning, existing, observations):
    """Provisional suggestion only. Preview still requires the full review."""
    from cycling_planner.planner import events, outline
    result=options(snapshot,today)
    start=today+timedelta(days=7-today.weekday())
    week=outline(today,start,events(planning["events"]),1)["weeks"][0]
    focus=week["focus"]
    result["focus"]=focus
    from .season_week import season_projection
    from .models import Workout
    booked=set(Workout.objects.filter(user=user,date__gte=start,date__lt=start+timedelta(weeks=52)).values_list("date",flat=True).distinct())
    result["roadmap"]=season_projection(today,snapshot["competitions"],planning,observations,booked)
    race=next((e for e in planning["events"] if e["id"]==week["next_primary_event_id"]),None)
    if race:
        result["horizon"]=f"Prueba A · {race['date']} · {week['days_from_week_end_to_primary']} días desde el domingo de la semana propuesta."
    near=upcoming(snapshot,today)
    if near and near["priority"]=="B":
        label={"mtb":"MTB","road":"Carretera"}.get(near["discipline"],near["discipline"])
        result["horizon"]=(f"Secundaria · {near['date']} · {label} · {near['distance_km'] or '—'} km · {near['elevation_m'] or '—'} m. "
                           "Orienta el recorrido de la salida principal. La fase se calcula con las pruebas A y las competiciones inmediatas. "
                           +result.get("horizon",""))
    if near and near["priority"]=="B" and result["roadmap"][0]["tag"]=="specific" and snapshot["profile"].get("experience")=="advanced":
        race=dict(near,discipline="mtb_other" if near["discipline"]=="mtb" else near["discipline"])
        if focus=="aerobic_foundation_review":
            focus="specificity_review"
            result["focus"]=focus
    mode=result["suggested"].split("/")[0]
    wb=snapshot["wellbeing"] or {}
    scores=[wb.get(k) or 0 for k in ("sleep","legs","motivation","stress")]
    if min(scores)<3:
        result["reason"]="Revisa las sensaciones de hoy antes de planificar. El borrador puede quedar bloqueado."
    elif focus=="post_event_review":
        result.update(suggested=mode+"/deload",reason="Descarga propuesta por la competición de la semana previa. Puedes cambiarla.")
    elif focus in ("competition_review","taper_review"):
        result["reason"]="Resistencia suave por proximidad de competición. Revisa el volumen y la recuperación."
    elif scores.count(3)>=2:
        result.update(suggested=mode+"/deload",reason="Dos o más sensaciones en el punto medio. Se propone reducir minutos como precaución.")
    elif _subjective_decline(user,today):
        result.update(suggested=mode+"/deload",reason="Descarga orientativa: han descendido dos o más medianas de sensaciones. Revisa las condiciones y el volumen antes de elegir.")
    elif (mode=="power" and min(scores)>=4 and not existing and race and
          max(planning["availability"]["daily_minutes"].values(),default=0)>=50 and
          focus in ("development_review","specificity_review")):
        preferred="vo2" if race["discipline"]=="mtb_other" else "threshold"
        for kind in ([preferred,"tempo"] if focus=="specificity_review" else ["tempo"]):
            if kind in result["choices"] and progression(user,today,kind,result["references"]["power"]["watts"]):
                result.update(suggested="power/"+kind,reason=f"Propuesta de {result['choices'][kind]} por la fase de temporada y una sesión similar completada y valorada. Requiere revisión y 50 minutos disponibles.")
                break
    if result["references"].get("power",{}).get("source")=="profile" and "FTP del perfil" not in result["reason"]:
        result["reason"]+=" Confirma la vigencia del FTP del perfil antes de usar potencia."
    return result
