"""Conservative decision support, not a medical or training prescription engine."""
from __future__ import annotations
from .metrics import (InputError, number, positive, optional_number, integer, iso_date, boolean, obj,
                      calculate_activity, power_zones, hr_zones, load_history, durability, rd)

VERSION="0.1.0"
DISCIPLINES={"mtb_marathon","mtb_xco","road","indoor"}
WEEKDAYS=("mon","tue","wed","thu","fri","sat","sun")
WELLBEING=("sleep","legs","stress","motivation")

def assess_profile(p):
    p=obj(p,"athlete")
    ftp=optional_number(p.get("ftp_w"),"athlete.ftp_w",minimum=1e-9,maximum=3000)
    ftp_ok=boolean(p.get("ftp_confirmed",False),"athlete.ftp_confirmed")
    hr=optional_number(p.get("hr_max_bpm"),"athlete.hr_max_bpm",minimum=1e-9,maximum=300)
    hr_ok=boolean(p.get("hrmax_confirmed",False),"athlete.hrmax_confirmed")
    if ftp_ok and ftp is None:raise InputError("FTP confirmado sin valor")
    if hr_ok and hr is None:raise InputError("FCmáx confirmada sin valor")
    has_power=boolean(p.get("has_power",False),"athlete.has_power")
    has_hr=boolean(p.get("has_hr",False),"athlete.has_hr")
    pref=p.get("preference","auto")
    if pref not in ("auto","power","hr","rpe"):raise InputError("athlete.preference inválida")
    modes=[]
    pzones=power_zones(ftp) if ftp_ok and has_power else None
    hzones=hr_zones(hr if hr_ok else None,p.get("hr_thresholds")) if has_hr else None
    if pzones:modes.append("power")
    if hzones and hzones["status"]=="confirmed":modes.append("hr_thresholds")
    elif hzones and hzones["status"]=="provisional_classification_only":modes.append("hr_provisional")
    modes.append("rpe")
    mode={"power":"power","hr":"hr_thresholds","rpe":"rpe"}.get(pref)
    if pref=="hr" and "hr_provisional" in modes:mode="hr_provisional"
    chosen=(modes[0] if pref=="auto" else mode if mode in modes else "rpe")
    return {"available_modes":modes,"selected_mode":chosen,"preference":pref,"fallback":pref!="auto" and mode not in modes,"power_zones":pzones,"hr_zones":hzones,"note":"Zonas descriptivas, no objetivos de sesión; el FTP/FCmáx históricos de actividades se suministran por separado."}

def check_context(c,profile,history=None):
    if c is None:return {"status":"not_requested","draft_allowed":False,"rules":[]}
    c=obj(c,"context");today=iso_date(c.get("date"),"context.date")
    flags=[]; blockers=[]
    def add(id,status,message,refs=()):
        flags.append({"rule_id":id,"status":status,"message":message,"source_ids":list(refs)})
    symptoms=c.get("symptoms","unknown")
    if symptoms not in ("none","present","unknown"):raise InputError("symptoms: none, present, unknown")
    if symptoms=="present":
        blockers.append("symptoms");add("SAFE-01","block","No generar ejercicio ante síntomas informados. Solicitar valoración profesional si procede; este módulo no realiza triaje ni diagnóstico.",["REF-042","REF-066"])
    elif symptoms=="unknown":
        blockers.append("symptoms_unknown");add("SAFE-01","block","Estado de síntomas no informado. Confirmarlo antes de preparar una sesión.")
    wellbeing=obj(c.get("wellbeing",{}),"wellbeing")
    if set(wellbeing)-set(WELLBEING):raise InputError("bienestar: solo sleep, legs, stress y motivation; escala 1–5, 5 favorable")
    wb={k:integer(wellbeing[k],f"wellbeing.{k}",minimum=1,maximum=5) for k in WELLBEING if wellbeing.get(k) is not None}
    missing=[k for k in WELLBEING if k not in wb]
    if missing:
        blockers.append("wellbeing_missing");add("REC-01","review","Faltan sensaciones: "+", ".join(missing)+". No imputar valores ni calcular una preparación compuesta.",["REF-042","REF-050","REF-063"])
    low=[k for k,v in wb.items() if v<=2]
    if low:
        blockers.append("wellbeing_low");add("REC-02","review","Percepciones poco favorables en "+", ".join(low)+". Revisar descanso y carga antes de aumentar intensidad. Corte operativo de revisión, no umbral clínico.",["REF-042","REF-050","REF-064"])
    hrv=c.get("hrv")
    if hrv is not None:
        hrv=obj(hrv,"hrv");same=boolean(hrv.get("same_protocol",False),"hrv.same_protocol")
        current=optional_number(hrv.get("rmssd_ms"),"hrv.rmssd_ms",minimum=1e-9,maximum=1000)
        base=optional_number(hrv.get("baseline_rmssd_ms"),"hrv.baseline_rmssd_ms",minimum=1e-9,maximum=1000)
        change=rd(100*(current-base)/base) if same and current is not None and base is not None else None
        add("REC-03","information","Cambio HRV descriptivo: "+(f"{change}% respecto a línea base comparable." if change is not None else "no calculable por falta de comparabilidad.")+" No determina por sí solo la carga.",["REF-061","REF-063","REF-074"])
    else:change=None
    available=c.get("available_minutes_by_weekday")
    cap=None
    if available is None:
        blockers.append("availability_missing");add("CAL-01","block","Falta disponibilidad diaria explícita.")
    else:
        available=obj(available,"available_minutes_by_weekday")
        if set(available)-set(WEEKDAYS):raise InputError("días: mon,tue,wed,thu,fri,sat,sun")
        available={k:integer(v,f"available.{k}",maximum=1440) for k,v in available.items()}
        cap=available.get(WEEKDAYS[today.weekday()])
        if cap is None:
            blockers.append("day_unknown");add("CAL-01","block","Disponibilidad del día no informada.")
        elif cap==0:
            blockers.append("rest_day");add("CAL-02","block","Este día está reservado al descanso; no programar sesión.")
    weekly=c.get("weekly_minutes_limit");used=c.get("used_week_minutes")
    weekly=integer(weekly,"weekly_minutes_limit",maximum=10080) if weekly is not None else None
    used=integer(used,"used_week_minutes",maximum=10080) if used is not None else None
    if weekly is None or used is None:
        blockers.append("weekly_budget_unknown");add("CAL-03","block","Falta presupuesto semanal o minutos ya comprometidos; no asumir cero.")
    else:
        remaining=max(0,weekly-used);cap=min(cap,remaining) if cap is not None else None
        if remaining==0:blockers.append("weekly_budget_exhausted");add("CAL-03","block","Presupuesto semanal agotado.")
    if history is not None:
        # History cannot include future days or be stale for this decision (today or yesterday).
        last=iso_date(history["days"][-1]["date"],"computed_history.end")
        if last>today:raise InputError("history contiene fechas posteriores a context.date")
        if (today-last).days>1 or history["last_7_days_tss"] is None:
            add("LOAD-01","review","Historial reciente incompleto o desactualizado. No inferir tendencia de carga.",["REF-042","REF-051"])
            blockers.append("history_incomplete")
        elif history["previous_7_days_tss"] is not None:
            add("LOAD-01","information","Totales TSS de potencia de dos ventanas completas disponibles; comparación descriptiva, sin umbral de lesión.",["REF-042","REF-051"])
        else:add("LOAD-01","information","Solo una ventana semanal completa; no calcular cambio respecto a una semana incompleta.",["REF-042"])
    else:
        # For HR-only riders TSS history may not exist, but explicit recent review can support a manual draft.
        review=boolean(c.get("recent_load_reviewed",False),"recent_load_reviewed")
        add("LOAD-01","review" if not review else "information","Sin serie TSS completa; no estimarla con FC. "+("Revisión manual de carga reciente indicada." if review else "Revisión manual de carga reciente pendiente."),["REF-042","REF-049","REF-051"])
        if not review:blockers.append("load_review_missing")
    event=c.get("event")
    event_info=None
    if event is not None:
        event=obj(event,"event");evdate=iso_date(event.get("date"),"event.date")
        discipline=event.get("discipline")
        if not isinstance(discipline,str) or discipline not in DISCIPLINES:raise InputError("event.discipline inválida")
        days=(evdate-today).days
        window=integer(c.get("taper_review_window_days",21),"taper_review_window_days",minimum=1,maximum=42)
        priority=event.get("priority")
        if priority is not None and not isinstance(priority,str):raise InputError("event.priority debe ser texto")
        event_info={"date":evdate.isoformat(),"days_until":days,"discipline":discipline,"taper_review_window_days":window,"priority":priority}
        if days<0:
            blockers.append("event_past");add("EVT-01","review","Evento pasado; actualizar objetivo o revisar recuperación poscompetición.",["REF-060","REF-046"])
        elif days==0:
            blockers.append("race_day");add("EVT-01","block","Día de competición; no crear entrenamiento adicional automáticamente.",["REF-046"])
        elif days<=window:
            add("EVT-02","review","Candidato a revisión de puesta a punto. Ventana configurable, no reducción automática del volumen.",["REF-046","REF-047","REF-048"])
        else:add("EVT-02","information","Competición fuera de la ventana de revisión de taper.",["REF-046"])
        if discipline.startswith("mtb"):add("EVT-03","information","Considerar demanda específica del MTB y distinguir XCO de maratón.",["REF-082","REF-083"])
        elif discipline=="road":add("EVT-03","information","Considerar duración, desnivel y potencia sostenida de la prueba; no copiar volumen de élite.",["REF-006","REF-037"])
    else:add("EVT-01","information","No se indicó competición; no inventar fecha.")
    if profile is None:
        blockers.append("profile_missing");add("PROF-01","block","No hay perfil de ciclista validado.")
    elif profile.get("fallback"):
        add("PROF-01","review","Modalidad preferida no calibrada; RPE disponible en modo descriptivo, no sustituye vatios ni umbrales.")
    add("POL-01","information","Este prototipo no autoriza objetivos de vatios, pulsaciones, series, nutrición ni progresiones automáticas. Revisión humana obligatoria.")
    return {"status":"blocked_or_review" if blockers else "ready_for_manual_draft_review","draft_allowed":False,"manual_review_eligible":not blockers,"max_available_minutes":cap,"wellbeing_reported":wb,"hrv_change_pct_if_comparable":change,"event":event_info,"blockers":blockers,"rules":flags,"prescription_enabled":False}

def evaluate(payload):
    payload=obj(payload,"payload")
    unknown=set(payload)-{"athlete","activity","history","durability","context"}
    if unknown:raise InputError("campos raíz desconocidos: "+", ".join(sorted(unknown)))
    if not payload or all(v is None for v in payload.values()):raise InputError("entrada vacía")
    profile=assess_profile(payload["athlete"]) if payload.get("athlete") is not None else None
    activity=calculate_activity(payload["activity"]) if payload.get("activity") is not None else None
    history=load_history(payload["history"]) if payload.get("history") is not None else None
    dur=durability(payload["durability"]) if payload.get("durability") is not None else None
    decision=check_context(payload.get("context"),profile,history)
    return {"engine_version":VERSION,"mode":"research_prototype_no_prescription","profile":profile,"activity":activity,"load_history":history,"durability":dur,"decision":decision}
