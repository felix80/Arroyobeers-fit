"""Experimental, deterministic endurance planner. No external inference.

Numeric caps below are conservative application policies, not validated
physiological thresholds or claims that a study prescribes these values.
"""
from datetime import timedelta
from .models import Activity, Competition, FTPRecord, HRThresholdRecord, Profile, SeasonBlock, Wellbeing, Workout
from .coach import EVIDENCE, inspect_plan, parse_plan

VERSION = "local-1"
MIN_SESSION = 20
MAX_SESSION = 180
MAX_DAYS = 5


def _step(minutes, intensity, ftp=None, percentages=None):
    if ftp is not None and percentages:
        low, high = (round(ftp*p/100) for p in percentages)
        return {"seconds": minutes*60, "intensity": intensity, "target": "power", "low": low, "high": high}
    return {"seconds": minutes*60, "intensity": intensity, "target": "open", "low": None, "high": None}


def _session(day, minutes, kind, ftp, hr):
    warm = min(10, minutes//4)
    cool = min(10, minutes//4)
    main = minutes-warm-cool
    steps = [_step(warm, "warmup", ftp, (45,55))]
    if kind == "tempo":
        # One short, controlled block only; never VO2max, sprint or maximal tests.
        block = min(15, main//2)
        steps += [_step(block, "interval", ftp, (70,75)),
                  _step(main-block, "active", ftp, (50,60))]
        title = "Resistencia con tempo controlado"
        description = f"{warm} min suaves, {block} min a esfuerzo 4–5/10 sin forzar, {main-block} min suaves, {cool} min de vuelta a la calma."
    else:
        recovery = kind == "recovery"
        steps.append(_step(main, "recovery" if recovery else "active", ftp, (45,55) if recovery else (50,65)))
        title = "Rodaje de recuperación" if recovery else "Resistencia aeróbica suave"
        description = f"{warm} min suaves, {main} min a esfuerzo {'1–2' if recovery else '2–3'}/10 con conversación cómoda, {cool} min suaves."
    steps.append(_step(cool, "cooldown", ftp, (45,55)))
    if ftp is not None:
        description += f" Objetivos orientativos calculados con FTP histórico confirmado de {ftp} W; reduce los vatios si el esfuerzo percibido supera el indicado."
    elif hr is not None:
        description += f" Pulso: mantén los tramos suaves por debajo del primer umbral registrado ({hr.vt1_bpm} ppm); el FIT tiene objetivos libres, no persigas pulsaciones. En el bloque moderado, guía por sensaciones."
    else:
        description += " Objetivos libres por sensaciones; no se han inferido vatios ni pulsaciones."
    description += " No fuerces si cambian tus sensaciones; ante dolor o síntomas, interrumpe el ejercicio."
    return {"date": str(day), "title": title, "minutes": minutes, "description": description, "steps": steps}


def profile_setup(profile):
    """Report exact requirements, without inventing time or physiological inputs."""
    names = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    limits = (profile.daily_limits or {}) if profile else {}
    rest = (profile.rest_days or []) if profile else []
    weekly = int(profile.weekly_hours * 60) if profile else 0
    days = [{"day": name, "minutes": limits.get(str(i)), "rest": i in rest}
            for i, name in enumerate(names)]
    missing = []
    if weekly < MIN_SESSION:
        missing.append("Horas semanales: indica al menos 20 minutos de tiempo disponible a la semana.")
    if not any(not d["rest"] and type(d["minutes"]) is int and d["minutes"] >= MIN_SESSION for d in days):
        missing.append("Disponibilidad diaria: asigna al menos 20 minutos a un día que no sea de descanso. El texto libre de disponibilidad no establece estos límites.")
    return {"ready": not missing, "missing": missing, "weekly_minutes": weekly, "days": days}


def create_proposal(user, today, *, history_confirmed, ready):
    # Next full Monday-Sunday; always within the existing importer horizon.
    start = today-timedelta(days=today.weekday())+timedelta(days=7)
    end = start+timedelta(days=6)
    result = {"engine": VERSION, "start": str(start), "end": str(end), "status": "blocked",
              "reasons": [], "plan": {"sessions": []}, "sessions": [], "minutes": 0,
              "budget_minutes": None, "existing_minutes": 0, "observed_minutes": [],
              "evidence": [], "notice": "Piloto de reglas conservadoras; los topes numéricos son heurísticas de software, no prescripciones clínicas ni garantía de rendimiento. Revisa antes de guardar."}
    reasons = result["reasons"]
    evidence_ids = {"E1", "E11", "E12"}
    def finish():
        result["evidence"] = [{"id": e["id"], "title": e["title"], "url": e["url"], "summary": e["summary"]}
                              for e in EVIDENCE if e["id"] in evidence_ids]
        return result

    if not ready:
        reasons.append("No se ha confirmado que puedas entrenar. Si tienes dolor, enfermedad o síntomas, no generes una sesión y busca valoración apropiada.")
    if not history_confirmed:
        reasons.append("Confirma que las actividades de las últimas dos semanas representan tu entrenamiento real.")
    profile = Profile.objects.filter(user=user).first()
    result["setup"] = profile_setup(profile)
    reasons.extend(result["setup"]["missing"])
    if reasons:
        return finish()

    # Two equal completed rolling windows, excluding the current incomplete day.
    recent = list(Activity.objects.filter(user=user, date__range=(today-timedelta(days=14),today-timedelta(days=1))).values_list("date", "minutes"))
    periods = [[(day, mins) for day, mins in recent if lower <= day < upper] for lower, upper in
               [(today-timedelta(days=14),today-timedelta(days=7)),(today-timedelta(days=7),today)]]
    volumes = [sum(mins for _, mins in period) for period in periods]
    counts = [len({day for day, _ in period}) for period in periods]
    result["observed_minutes"] = volumes
    if min(volumes) < MIN_SESSION or min(counts) == 0:
        reasons.append("Faltan actividades suficientes en una de las dos ventanas de siete días. No se inventa una carga de partida.")
        return finish()

    # Policy: never increase the observed minimum or the user's time budget.
    budget = min(min(volumes), int(profile.weekly_hours*60))
    session_cap = min(MAX_SESSION,max(mins for _,mins in recent))
    day_cap = min(MAX_DAYS,min(counts))
    reasons.append(f"Tope inicial: menor volumen registrado de dos ventanas completas ({volumes[0]} y {volumes[1]} min), limitado por las horas del perfil. Sin incremento automático.")

    existing = list(Workout.objects.filter(user=user,date__range=(start,end)).values_list("date","minutes"))
    occupied = {day for day,_ in existing}
    existing_minutes = sum(mins for _,mins in existing)
    result["existing_minutes"] = existing_minutes
    if existing:
        reasons.append(f"Se conservan {len(existing)} sesiones previstas ({existing_minutes} min); se descuentan del presupuesto.")
    blocks = list(SeasonBlock.objects.filter(user=user,start__lte=end,end__gte=start).values_list("focus","weekly_minutes"))
    block_limits = [mins for _, mins in blocks if mins is not None]
    if block_limits:
        budget = min(budget,min(block_limits))
        reasons.append("Se respeta el menor límite semanal de los bloques de temporada coincidentes.")
    recovery_block = any(focus in ("recovery","taper") for focus,_ in blocks)
    racing = list(Competition.objects.filter(user=user,date__range=(start-timedelta(days=2),end+timedelta(days=7))).values_list("date","priority"))
    # Reserve competition day and adjacent days. Unknown race duration is not counted as training.
    reserved = {day+timedelta(days=offset) for day,_ in racing for offset in (-1,0,1)}
    if racing:
        evidence_ids.add("E9")
        reasons.append("Competición cercana: se reservan el día anterior, el de la prueba y el posterior; se reduce el presupuesto de entrenamiento, sin estimar la duración de la carrera.")
    if recovery_block:
        reasons.append("Bloque de recuperación o puesta a punto: se aplica un límite de volumen reducido.")

    recent_wellbeing = Wellbeing.objects.filter(user=user,date__range=(today-timedelta(days=2),today)).order_by("-date").first()
    diary = [getattr(recent_wellbeing,key,None) for key in ("sleep","legs","stress","motivation")]
    low_perception = any(value is not None and value<=2 for value in diary)
    hard_feedback = Workout.objects.filter(user=user,date__range=(today-timedelta(days=7),today),rpe__gte=8).exists()
    if low_perception:
        reasons.append("Una percepción reciente es baja (1–2/5). Se limita el volumen y se evitan bloques moderados; no se diagnostica fatiga.")
    if hard_feedback:
        reasons.append("Hay sesiones recientes con RPE declarado de 8/10 o más; se reduce el presupuesto y se evitan bloques moderados.")
    reduced = bool(racing or recovery_block or low_perception or hard_feedback)
    if reduced:
        budget = budget*60//100
    result["budget_minutes"] = budget
    remaining = max(0,budget-existing_minutes)
    slots = max(0,day_cap-len(occupied))
    if remaining < MIN_SESSION or slots==0:
        reasons.append("El calendario o el límite de volumen/días no dejan espacio para añadir sesiones.")
        return finish()

    candidates = {}
    for i in range(7):
        day=start+timedelta(days=i)
        limit=profile.daily_limits.get(str(i))
        if i not in profile.rest_days and day not in occupied and day not in reserved and type(limit) is int:
            cap=min(limit,session_cap,45 if low_perception or hard_feedback else MAX_SESSION)
            if cap>=MIN_SESSION:
                candidates[day]=cap
    if not candidates:
        reasons.append("No hay días libres con al menos 20 minutos de disponibilidad declarada.")
        return finish()

    slots=min(slots,len(candidates),remaining//MIN_SESSION)
    chosen=[]
    # Prefer separation; larger capacity breaks ties. No requirement to fill the cap.
    for _ in range(slots):
        def rank(day):
            neighbors = occupied|set(chosen)
            separation=min((abs((day-d).days) for d in neighbors),default=7)
            return (separation,candidates[day],-day.weekday())
        day=max(candidates.keys()-set(chosen),key=rank)
        chosen.append(day)
    durations={day:MIN_SESSION for day in chosen}
    left=remaining-MIN_SESSION*len(chosen)
    while left>=5:
        expandable=[day for day in chosen if durations[day]+5<=candidates[day]]
        if not expandable:
            break
        day=min(expandable,key=lambda d:(durations[d]/candidates[d],d))
        durations[day]+=5
        left-=5

    ftp=None
    hr=None
    if profile.intensity_preference=="power" and profile.has_power is True:
        record=FTPRecord.objects.filter(user=user,date__lte=today).order_by("-date").first()
        # Staleness cap is a pilot policy; never reuse an undated profile FTP.
        if record and (today-record.date).days<=180:
            ftp=record.watts
            evidence_ids.add("E3")
        else:
            reasons.append("FTP histórico ausente o con más de 180 días: se utilizan sensaciones, sin vatios inventados.")
    elif profile.intensity_preference=="heart_rate" and profile.has_hr is True:
        hr=HRThresholdRecord.objects.filter(user=user,date__lte=today).order_by("-date").first()
        if hr and (today-hr.date).days<=180:
            evidence_ids.add("E4")
            evidence_ids.add("E5")
        else:
            hr=None
            reasons.append("Umbrales de pulso ausentes o antiguos: se utilizan sensaciones.")
    if ftp is None and hr is None:
        reasons.append("Intensidad por sensaciones, sin asumir sensores ni umbrales.")
    elif hr is not None:
        reasons.append("Guía de pulso por umbral confirmado; FIT con pasos libres para evitar perseguir una FC.")
    else:
        reasons.append("Objetivos de potencia orientativos con FTP confirmado; no se infieren umbrales fisiológicos.")

    # Only a single controlled moderate block under restrictive criteria.
    tempo=None
    if (not reduced and not existing and len(chosen)>=3 and min(counts)>=3
            and profile.experience in ("intermediate","advanced")
            and all(value is not None and value>=3 for value in diary)
            and not any(focus in ("base","other") for focus,_ in blocks)
            and volumes[1]>=volumes[0]*80//100):
        options=[day for day in sorted(chosen) if durations[day]>=45 and
                 all(abs((day-other).days)>1 for other in chosen if other!=day)]
        if options:
            tempo=options[0]
            reasons.append("Un único bloque moderado y controlado se permite por historial, experiencia y percepciones declaradas; no constituye prueba de recuperación.")
    if tempo is None:
        reasons.append("No se cumplen los criterios del piloto para introducir intensidad moderada: solo rodajes suaves o recuperación.")
    sessions=[_session(day,durations[day],"tempo" if day==tempo else "recovery" if reduced else "endurance",ftp,hr)
              for day in sorted(chosen)]
    plan={"sessions":sessions}
    checked=inspect_plan(user,parse_plan(plan,today))
    if any(row["status"]!="new" for row in checked):
        reasons.append("El calendario ha cambiado durante la generación. Vuelve a generar la propuesta.")
        return finish()
    result.update(status="preview",plan=plan,sessions=checked,minutes=sum(row["minutes"] for row in sessions))
    return finish()
