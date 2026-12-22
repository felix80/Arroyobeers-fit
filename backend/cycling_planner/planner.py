"""Research prototype: season outlines and bounded human-review-only weekly drafts."""
from datetime import timedelta
from math import floor
from collections import defaultdict
from copy import deepcopy
from cycling_engine.metrics import InputError,obj,arr,integer,boolean,iso_date,rd
from cycling_analysis import analyze
from garmin_bridge import build_report

VERSION="0.9.0"
DAY=timedelta(days=1)
DAYS=("mon","tue","wed","thu","fri","sat","sun")
DISC=("road","mtb_marathon","mtb_xco","mtb_other","gravel","indoor","other")
MIN_SESSION=20
# Software limits deliberately not physiological cut-offs.
MAX_SESSION=180
MAX_DAYS=5
CATALOG={
 "endurance":{"status":"draft_only","refs":["REF-037","REF-072","REF-086"]},
 "recovery":{"status":"draft_only","refs":["REF-042","REF-050"]},
 "durability":{"status":"concept_only","refs":["REF-078","REF-079","REF-080"]},
 "tempo":{"status":"concept_only","refs":["REF-072","REF-086"]},
 "threshold":{"status":"concept_only","refs":["REF-018","REF-072"]},
 "vo2max":{"status":"concept_only","refs":["REF-054","REF-058","REF-087"]},
 "strength":{"status":"concept_only","refs":["REF-021","REF-022"]},
 "sprint":{"status":"concept_only","refs":["REF-060","REF-037"]},
 "specificity":{"status":"concept_only","refs":["REF-037","REF-082"]},
 "taper":{"status":"manual_review_only","refs":["REF-046","REF-047","REF-048"]},
}
def text(v,name,maxlen=150):
    if not isinstance(v,str) or not v.strip() or len(v)>maxlen:raise InputError(name+": texto inválido")
    return v

def events(raw):
    out=[];ids=set()
    for e in arr(raw,"events"):
        e=obj(e,"event");eid=text(e.get("id"),"event.id",100)
        if eid in ids:raise InputError("Evento duplicado")
        ids.add(eid);disc=e.get("discipline");priority=e.get("priority")
        if disc not in DISC or priority not in ("A","B","C","unknown"):raise InputError("Disciplina/prioridad inválida")
        out.append({"id":eid,"date":iso_date(e.get("date"),"event.date"),"discipline":disc,"priority":priority,
            "estimated_minutes":integer(e["estimated_minutes"],"race minutes",minimum=1,maximum=1440) if e.get("estimated_minutes") is not None else None})
    if len(out)>200:raise InputError("Demasiados eventos")
    return sorted(out,key=lambda e:(e["date"],("A","B","C","unknown").index(e["priority"]),e["id"]))

def outline(today,start,event_list,weeks):
    out=[]
    for i in range(weeks):
        left=start+timedelta(weeks=i);right=left+timedelta(days=6)
        within=[e for e in event_list if left<=e["date"]<=right]
        previous=[e for e in event_list if left-timedelta(days=7)<=e["date"]<left]
        # Only A classified as primary by athlete; don't silently promote B or unknown.
        upcoming=[e for e in event_list if e["date"]>right and e["priority"]=="A"]
        target=upcoming[0] if upcoming else None
        nearby=[e for e in event_list if right<e["date"]<=right+timedelta(days=7)]
        next_secondary=next((e for e in event_list if e["date"]>right and e["priority"]=="B"),None)
        gap=(target["date"]-right).days if target else None
        if within:focus="competition_review"
        elif previous:focus="post_event_review"
        elif nearby or (gap is not None and gap<=21):focus="taper_review"
        elif gap is not None and gap<=42:focus="specificity_review"
        elif gap is not None and gap<=70:focus="development_review"
        else:focus="aerobic_foundation_review"
        out.append({"week_start":left.isoformat(),"week_end":right.isoformat(),"focus":focus,
            "event_ids":[e["id"] for e in within],"prior_event_ids":[e["id"] for e in previous],
            "upcoming_event_ids":[e["id"] for e in nearby],"next_primary_event_id":target["id"] if target else None,
            "days_from_week_end_to_primary":gap,
            "next_secondary_event_id":next_secondary["id"] if next_secondary else None,
            "planned_volume_minutes":None,"sessions":None,
            "status":"conceptual_not_prescribed"})
    # Group contiguous weeks with identical focus and same primary goal; no fixed mesocycle loads.
    blocks=[]
    for w in out:
        if blocks and blocks[-1]["focus"]==w["focus"] and blocks[-1]["next_primary_event_id"]==w["next_primary_event_id"]:
            blocks[-1]["end"]=w["week_end"];blocks[-1]["weeks"]+=1
        else:blocks.append({"start":w["week_start"],"end":w["week_end"],"focus":w["focus"],"next_primary_event_id":w["next_primary_event_id"],"weeks":1})
    return {"weeks":out,"blocks":blocks,"note":"Esquema orientativo, no periodización fisiológica validada. Ventanas 7/21/42/70 días son convenciones de planificación; no fijan una duración óptima de taper ni mesociclo."}

def history_from_phase5(result):
    byday=defaultdict(list)
    for r in result["activities"]:byday[r["date"]].append(r["duration_s"])
    return [{"date":r["date"],"status":r["status"],"sessions_s":byday[r["date"]]} for r in result["daily"]]

def native_history(report,confirmed):
    supplied={}
    for row in arr(confirmed,"verified_days"):
        r=obj(row,"verified day");day=iso_date(r.get("date"),"verified day.date").isoformat()
        if day in supplied or r.get("status") not in ("complete","rest","unknown"):raise InputError("Día duplicado o estatus inválido")
        supplied[day]=r["status"]
    byday=defaultdict(list)
    for r in report["native_activities"]:byday[r["date"]].append(r["duration_s"])
    known={r["date"] for r in report["native_daily"]}
    if set(supplied)-known:raise InputError("Día de verificación fuera de los 90 días")
    out=[]
    for r in report["native_daily"]:
        d=r["date"];s=supplied.get(d,"unknown");durations=byday[d]
        if (s=="rest" and durations) or (s=="complete" and not durations):raise InputError("Confirmación diaria incompatible con actividades")
        out.append({"date":d,"status":s,"sessions_s":durations})
    return out

def calibration(p,today):
    athlete=obj(p.get("athlete",{}),"athlete")
    cal=obj(p.get("calibration",{}),"calibration")
    mode=athlete.get("preference","auto")
    if mode not in ("auto","power","hr","rpe"):raise InputError("Preferencia inválida")
    for key in ("has_power","has_hr"):
        if athlete.get(key) is not None:boolean(athlete[key],key)
    def dated(c,key):
        row=c.get(key)
        if row is None:return None
        row=obj(row,key);d=iso_date(row.get("date"),key+".date")
        if d>today:raise InputError("Fecha futura de calibración")
        ok=boolean(row.get("confirmed",False),"confirmed")
        return row if ok and (today-d).days<=180 else None
    pw=dated(cal,"ftp"); hr=dated(cal,"hr_thresholds")
    ftp=integer(pw["watts"],"ftp.watts",minimum=40,maximum=700) if pw is not None and "watts" in pw else None
    if hr is not None:
        lo=integer(hr.get("lt1_bpm"),"lt1",minimum=30,maximum=239)
        hi=integer(hr.get("lt2_bpm"),"lt2",minimum=31,maximum=240)
        if lo>=hi:raise InputError("Umbrales desordenados")
    else:lo=None
    # fallback follows preference; never invent wattage or estimate FCmax.
    if mode in ("power","auto") and athlete.get("has_power") is True and ftp is not None:
        return {"mode":"power","ftp_w":ftp,"calibration_date":pw["date"],"lt1_bpm":None}
    if mode in ("hr","auto") and athlete.get("has_hr") is True and lo is not None:
        return {"mode":"heart_rate_guidance","ftp_w":None,"calibration_date":hr["date"],"lt1_bpm":lo}
    return {"mode":"rpe_open","ftp_w":None,"lt1_bpm":None,"calibration_date":None}

def step(minutes,kind,target,low_fraction,high_fraction):
    ftp=target["ftp_w"]
    return {"seconds":minutes*60,"intensity":kind,
            "target":"power" if ftp is not None else "open",
            "low":round(ftp*low_fraction) if ftp is not None else None,
            "high":round(ftp*high_fraction) if ftp is not None else None}

def session(d,m,kind,target):
    # Conservative low-intensity template; not physiologically validated.
    warm=min(10,m//4);cool=warm;main=m-warm-cool
    lo,hi=(.45,.55) if kind=="recovery" else (.55,.65)
    steps=[step(warm,"warmup",target,.45,.55),step(main,"recovery" if kind=="recovery" else "active",target,lo,hi),step(cool,"cooldown",target,.45,.55)]
    description="Borrador orientativo. Mantén un esfuerzo cómodo y conversación fácil; no persigas el objetivo si el esfuerzo aumenta."
    if target["mode"]=="heart_rate_guidance":description+=f" Guía individual: tramos suaves por debajo de LT1 registrado ({target['lt1_bpm']} ppm), sin objetivo FIT cerrado."
    if target["mode"]=="power":description+=" Rangos de ensayo basados en FTP confirmado, no umbral fisiológico."
    return {"date":d.isoformat(),"minutes":m,"title":"Recuperación suave" if kind=="recovery" else "Resistencia aeróbica suave",
        "description":description,"steps":steps}

def _plan(today,history,p,context,source):
    p=obj(p,"planning")
    if set(p)-{"events","weeks","availability","existing_sessions","calendar_confirmed","history_confirmed","athlete","calibration","recovery_review","reviewed_weekly_cap_minutes","recent_hard_effort_reviewed","recent_load_status"}:raise InputError("Campos de planificación desconocidos")
    start=today-timedelta(days=today.weekday())+timedelta(days=7);end=start+timedelta(days=6)
    ev=events(p.get("events",[]));weeks=integer(p.get("weeks",26),"weeks",minimum=1,maximum=52)
    season=outline(today,start,ev,weeks)
    blockers=[];notes=[]
    result={"version":VERSION,"history_source":source,"as_of":today.isoformat(),"next_week_start":start.isoformat(),"next_week_end":end.isoformat(),
        "season":season,"events":[{**e,"date":e["date"].isoformat()} for e in ev],"session_catalog":deepcopy(CATALOG),
        "status":"blocked","blockers":blockers,"notes":notes,"draft":{"sessions":[]},"requires_human_review":True,"automatic_save":False,
        "prescription_enabled":False,"automatic_progression":False,"budget":None,"target":None}
    if not boolean(p.get("history_confirmed",False),"history_confirmed"):blockers.append("history_not_confirmed")
    if not boolean(p.get("calendar_confirmed",False),"calendar_confirmed"):blockers.append("calendar_not_confirmed")
    if not boolean(p.get("recent_hard_effort_reviewed",False),"recent_hard_effort_reviewed"):blockers.append("recent_effort_not_reviewed")
    load_status=p.get("recent_load_status","unknown")
    if load_status not in ("stable_for_draft","review_needed","unknown"):raise InputError("Estado de carga reciente inválido")
    if load_status!="stable_for_draft":blockers.append("recent_load_requires_review")
    c=obj(context or {},"context")
    if c.get("date")!=today.isoformat() or c.get("symptoms")!="none":blockers.append("current_symptoms_not_cleared")
    wb=obj(c.get("wellbeing",{}),"wellbeing")
    if any(wb.get(k) is None for k in ("sleep","legs","stress","motivation")):blockers.append("wellbeing_incomplete")
    else:
        vals=[integer(wb[k],k,minimum=1,maximum=5) for k in ("sleep","legs","stress","motivation")]
        if min(vals)<=2:blockers.append("wellbeing_review_required")
    ava=obj(p.get("availability",{}),"availability");limit=ava.get("weekly_minutes")
    weekly=integer(limit,"weekly_minutes",maximum=10080) if limit is not None else None
    daily=obj(ava.get("daily_minutes",{}),"daily_minutes")
    if set(daily)-set(DAYS):raise InputError("Día de disponibilidad desconocido")
    avail={k:integer(v,k,maximum=1440) for k,v in daily.items()}
    if weekly is None or weekly<MIN_SESSION or not any(v>=MIN_SESSION for v in avail.values()):blockers.append("availability_missing_or_insufficient")
    dates={r["date"]:r for r in history}
    recent=[]
    for offset in range(14,0,-1):
        d=(today-timedelta(days=offset)).isoformat()
        r=dates.get(d)
        if r is None or r["status"] not in ("complete","rest"):blockers.append("recent_days_not_verified");break
        recent.append(r["sessions_s"])
    vols=[];active=[];max_session=0
    if len(recent)==14:
        for period in (recent[:7],recent[7:]):
            vols.append(floor(sum(sum(s) for s in period)/60))
            active.append(sum(bool(s) for s in period))
        max_session=floor(max((v for daily_rows in recent for v in daily_rows),default=0)/60)
        if min(vols)<MIN_SESSION or min(active)<1 or max_session<MIN_SESSION:blockers.append("insufficient_recent_training")
    # Rolling windows describe recent activity and still gate data quality; budget
    # only uses closed calendar weeks, never a partial week containing an open Sunday.
    monday=today-timedelta(days=today.weekday())
    closed=[]
    for offset in (2,1):
        left=monday-timedelta(weeks=offset)
        rows=[dates.get((left+timedelta(days=i)).isoformat()) for i in range(7)]
        verified=all(r is not None and r["status"] in ("complete","rest") for r in rows)
        periods=[r["sessions_s"] for r in rows] if verified else []
        closed.append({"week_start":left.isoformat(),"verified":verified,
            "minutes":floor(sum(sum(a) for a in periods)/60) if verified else None,
            "active_days":sum(bool(a) for a in periods) if verified else None,
            "max_session_minutes":floor(max((v for a in periods for v in a),default=0)/60) if verified else None})
    eligible=[r for r in closed if r["verified"]]
    if not closed[-1]["verified"]:blockers.append("closed_week_not_verified")
    elif any(r["minutes"]<MIN_SESSION or r["active_days"]<1 or r["max_session_minutes"]<MIN_SESSION for r in eligible):
        blockers.append("insufficient_closed_week_training")
    occupied=defaultdict(int)
    for row in arr(p.get("existing_sessions",[]),"existing_sessions"):
        r=obj(row,"existing session");d=iso_date(r.get("date"),"existing.date")
        if not start<=d<=end:raise InputError("Sesión existente fuera de semana solicitada")
        occupied[d]+=integer(r.get("minutes"),"existing.minutes",minimum=1,maximum=1440)
    races=[e for e in ev if start<=e["date"]<=end]
    near=[e for e in ev if start-timedelta(days=7)<=e["date"]<=end+timedelta(days=7)]
    reserve={e["date"]+timedelta(days=k) for e in near for k in (-1,0,1)}
    if any(d in occupied for d in reserve):blockers.append("existing_session_conflicts_with_race_buffer")
    if any(v>avail.get(DAYS[d.weekday()],0) for d,v in occupied.items()):blockers.append("existing_session_availability_conflict")
    if any(e["estimated_minutes"] is None for e in races):blockers.append("race_duration_unknown")
    race_minutes=sum(e["estimated_minutes"] or 0 for e in races)
    race_by_day=defaultdict(int)
    for e in races:race_by_day[e["date"]]+=e["estimated_minutes"] or 0
    if any(v>avail.get(DAYS[d.weekday()],0) for d,v in race_by_day.items()):blockers.append("race_availability_requires_review")
    race_days={e["date"] for e in races}
    if len(race_days)!=len(races):blockers.append("multiple_races_same_day")
    focus=season["weeks"][0]["focus"]
    review_focus=focus in ("competition_review","post_event_review","taper_review")
    reviewed=p.get("reviewed_weekly_cap_minutes")
    if reviewed is not None:reviewed=integer(reviewed,"reviewed_weekly_cap_minutes",maximum=10080)
    if review_focus:
        if not boolean(p.get("recovery_review",False),"recovery_review") or reviewed is None:blockers.append("event_or_recovery_budget_requires_review")
    target=calibration(p,today);result["target"]=target
    result["observed_recent"]={"weekly_minutes":vols,"active_days":active,"max_single_session_minutes":max_session if len(recent)==14 else None}
    result["closed_calendar_weeks"]=closed
    result["budget_basis"]="verified_closed_calendar_weeks"
    if blockers:
        result["blockers"]=sorted(set(blockers));return result
    baseline=min(r["minutes"] for r in eligible)
    max_session=max(r["max_session_minutes"] for r in eligible)
    cap=min(baseline,weekly,reviewed if reviewed is not None else weekly)
    daycap=min(MAX_DAYS,min(r["active_days"] for r in eligible))
    existing_total=sum(occupied.values());remaining=cap-existing_total-race_minutes
    result["budget"]={"cap_minutes":cap,"baseline_minutes":baseline,"existing_minutes":existing_total,"race_minutes":race_minutes,
                      "remaining_for_new_minutes":max(0,remaining),"max_training_days":daycap}
    occupied_days=set(occupied)|race_days
    slots=daycap-len(occupied_days)
    if remaining<MIN_SESSION or slots<=0:
        blockers.append("no_remaining_budget");return result
    from .periodization import MINUTES_AFTER_LONG
    if focus=="post_event_review":max_session=min(max_session,MINUTES_AFTER_LONG)
    durations=allocate_days(start,avail,max_session,occupied_days,reserve,slots,remaining)
    if not durations:blockers.append("no_available_days");return result
    chosen=list(durations)
    kind="recovery" if focus=="post_event_review" else "endurance"
    # Taper/recovery review does not itself produce a high-intensity target.
    draft=[session(d,durations[d],kind,target) for d in sorted(chosen)]
    result["draft"]={"sessions":draft}
    result["draft_minutes"]=sum(x["minutes"] for x in draft)
    result["status"]="draft_for_human_review"
    notes.extend(["Volumen no excede las semanas calendario cerradas verificadas ni los límites declarados. Si solo hay una semana cerrada verificada, no se presume la segunda.",
                  "Plantillas suaves únicamente. Los bloques de temporada son indicativos; no se produce intensidad avanzada ni progresión automática.",
                  "El borrador no se guarda ni se transfiere automáticamente. Reconfirmar síntomas, disponibilidad, calendario y recuperación antes de realizarlo."])
    return result

def verify_gear(planning,source):
    gear=obj(planning.get("athlete",{}),"athlete")
    if source is not None:
        source=obj(source,"source athlete")
        for key in ("has_power","has_hr"):
            if type(source.get(key)) is bool and type(gear.get(key)) is bool and source[key]!=gear[key]:
                raise InputError("Equipamiento contradictorio entre análisis y planificación")

def plan(payload):
    """Native new-engine input: phase 5 analysis data + planning preferences."""
    d=obj(payload,"payload")
    if set(d)!={"analysis_input","planning"}:raise InputError("Raíz requiere analysis_input y planning")
    src=obj(d["analysis_input"],"analysis_input")
    result=analyze(src)
    today=iso_date(result["as_of"],"as_of")
    # Events in the planning layer are authoritative; disallow silently conflicting dates.
    if src.get("events"):raise InputError("Use planning.events para objetivos de planificación")
    planning=obj(d["planning"],"planning")
    verify_gear(planning,src.get("athlete",{}))
    return _plan(today,history_from_phase5(result),planning,src.get("context"),"phase5_verified_calendar")

def plan_native(snapshot,expected_user_id,planning,verified_days,context):
    """Use phase 6 summarized records; human must attest each day, not the sync result."""
    report=build_report(snapshot,expected_user_id)
    today=iso_date(report["as_of"],"as_of")
    c=obj(context,"context")
    # Explicit planning events are required if the adapter already has competitions.
    p=obj(planning,"planning")
    verify_gear(p,report["quality"]["declared_sensor_availability"])
    native={(e["date"],e["discipline"]) for e in report["phase5_summary_only"]["events"] if e["date"]>=today.isoformat()}
    declared={(e["date"].isoformat(),e["discipline"]) for e in events(p.get("events",[])) if e["date"]>=today}
    # Native mtb_other can be refined by athlete to exact MTB subtype.
    for d,disc in native:
        if (d,disc) not in declared and not (disc=="mtb_other" and any((d,x) in declared for x in ("mtb_marathon","mtb_xco"))):
            raise InputError("Competición del historial no representada en planning.events")
    return _plan(today,native_history(report,verified_days),p,c,"phase6_native_plus_manual_day_verification")


def allocate_days(start,avail,max_session,occupied_days,reserve,slots,remaining):
    candidates={}
    for i,name in enumerate(DAYS):
        d=start+timedelta(days=i)
        if d not in occupied_days and d not in reserve:
            c=min(avail.get(name,0),max_session,MAX_SESSION)
            if c>=MIN_SESSION:candidates[d]=c
    if not candidates:return {}
    chosen=[]
    # Prefer separation; among equal separation prefer more capacity, then date.
    for _ in range(min(slots,len(candidates),remaining//MIN_SESSION)):
        def rank(d):
            neighbors=occupied_days|set(chosen)
            return (min((abs((d-e).days) for e in neighbors),default=7),candidates[d],-d.weekday())
        chosen.append(max(set(candidates)-set(chosen),key=rank))
    durations={d:MIN_SESSION for d in chosen};left=remaining-MIN_SESSION*len(chosen)
    while left>0:
        options=[d for d in chosen if durations[d]<candidates[d]]
        if not options:break
        d=min(options,key=lambda d:(durations[d]/candidates[d],d));increase=min(5,left,candidates[d]-durations[d]);durations[d]+=increase;left-=increase
    return durations
