"""Read-only adaptive weekly review. No automatic progression, write or prescription."""
from collections import defaultdict, Counter
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
import json
from math import floor, fsum
from cycling_engine.metrics import InputError, obj, arr, integer, boolean, iso_date, rd, optional_number
from cycling_analysis import analyze
from cycling_planner import plan, plan_native
from cycling_planner.planner import native_history
from garmin_bridge import build_report

VERSION="0.6.0"
DAY=timedelta(days=1)
STATES=("completed","partial","skipped","unknown")
ACTIONS=("maintain","reduce","consider_progression","unknown")

def ident(v,name):
    if not isinstance(v,str) or not v.strip() or len(v)>200:raise InputError(name+": identificador inválido")
    return v

def digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def exact_int(v,name,minimum=0,maximum=10080):
    if type(v) is not int:raise InputError(name+": se requiere entero")
    return integer(v,name,minimum=minimum,maximum=maximum)

def closed_week(today):
    start=today-timedelta(days=today.weekday()+7)
    return start,start+timedelta(days=6)

def read_previous(raw,today):
    p=obj(raw,"previous_plan")
    if set(p)-{"id","week_start","sessions","confirmed","weekly_availability_minutes"}:raise InputError("Campos de plan previo desconocidos")
    pid=ident(p.get("id"),"previous_plan.id")
    start,end=closed_week(today)
    if iso_date(p.get("week_start"),"previous_plan.week_start")!=start:raise InputError("El plan previo debe ser la última semana completa de lunes a domingo")
    sessions={}
    for raw in arr(p.get("sessions",[]),"previous_plan.sessions"):
        r=obj(raw,"previous session")
        if set(r)-{"id","date","minutes"}:raise InputError("Campos de sesión previa desconocidos")
        sid=ident(r.get("id"),"session.id")
        d=iso_date(r.get("date"),"session.date")
        if not start<=d<=end or sid in sessions:raise InputError("Sesión previa duplicada o fuera de semana")
        sessions[sid]={"id":sid,"date":d.isoformat(),"minutes":exact_int(r.get("minutes"),"session.minutes",minimum=1,maximum=1440)}
    if len(sessions)>100:raise InputError("Máximo 100 sesiones previas")
    confirmed=boolean(p.get("confirmed",False),"previous_plan.confirmed")
    old_avail=exact_int(p["weekly_availability_minutes"],"weekly_availability_minutes") if p.get("weekly_availability_minutes") is not None else None
    content={"id":pid,"week_start":start.isoformat(),"sessions":sorted(sessions.values(),key=lambda x:(x["date"],x["id"])),"confirmed":confirmed,"weekly_availability_minutes":old_avail}
    return content,sessions,start,end

def review_adherence(previous,review,today,activities,day_states):
    p,sessions,start,end=read_previous(previous,today)
    r=obj(review,"review")
    if set(r)-{"date","session_outcomes","action","reviewed_cap_minutes","unplanned_reviewed","missed_reviewed","other_load_reviewed","calendar_changes_reviewed"}:
        raise InputError("Campos de revisión desconocidos")
    if iso_date(r.get("date"),"review.date")!=today:raise InputError("Revisión caducada o futura")
    action=r.get("action","unknown")
    if action not in ACTIONS:raise InputError("Acción de revisión inválida")
    outcomes={};linked=set()
    rows={a["id"]:a for a in activities if start.isoformat()<=a["date"]<=end.isoformat()}
    for raw in arr(r.get("session_outcomes",[]),"session_outcomes"):
        o=obj(raw,"outcome")
        if set(o)-{"session_id","status","activity_ids"}:raise InputError("Campos de resultado desconocidos")
        sid=ident(o.get("session_id"),"session_id")
        if sid not in sessions or sid in outcomes:raise InputError("Sesión no existente o resultado duplicado")
        status=o.get("status")
        if status not in STATES:raise InputError("Estado de sesión inválido")
        ids=[ident(a,"activity_id") for a in arr(o.get("activity_ids",[]),"activity_ids")]
        if len(set(ids))!=len(ids) or set(ids)&linked:raise InputError("Actividad enlazada más de una vez")
        if not set(ids)<=set(rows):raise InputError("Actividad enlazada no presente en la semana verificada")
        if (status in ("completed","partial") and not ids) or (status in ("skipped","unknown") and ids):raise InputError("Estado y actividades enlazadas incompatibles")
        linked.update(ids);outcomes[sid]=(status,ids)
    detail=[];counts=Counter()
    for sid,s in sorted(sessions.items(),key=lambda x:(x[1]["date"],x[0])):
        status,ids=outcomes.get(sid,("unknown",[]));counts[status]+=1
        sec=fsum(rows[x]["duration_s"] for x in ids) if ids else None
        detail.append({"session_id":sid,"planned_date":s["date"],"planned_minutes":s["minutes"],
            "declared_outcome":status,"linked_activity_count":len(ids),
            "linked_observed_minutes":rd(sec/60) if sec is not None else None,
            "linked_observed_seconds":sec,
            "linked_dates":sorted({rows[x]["date"] for x in ids}),"intensity_adherence":"not_assessed",
            "rescheduled":any(rows[x]["date"]!=s["date"] for x in ids)})
    days=[{"date":(start+timedelta(days=i)).isoformat(),"status":day_states.get((start+timedelta(days=i)).isoformat(),"unknown")} for i in range(7)]
    complete=all(d["status"] in ("complete","rest") for d in days)
    total=fsum(a["duration_s"] for a in rows.values())
    link_sec=fsum(rows[x]["duration_s"] for x in linked)
    unlinked=[a for k,a in rows.items() if k not in linked]
    planned=sum(s["minutes"] for s in sessions.values())
    return p,r,action,{"week_start":start.isoformat(),"week_end":end.isoformat(),"calendar_complete":complete,"days":days,
        "planned_sessions":len(sessions),"planned_minutes":planned,"outcome_counts":{k:counts[k] for k in STATES},
        "observed_activities":len(rows),"observed_minutes":rd(total/60),
        "verified_actual_minutes":rd(total/60) if complete else None,
        "verified_actual_whole_minutes":floor(total/60) if complete else None,
        "linked_observed_minutes":rd(link_sec/60),"unplanned_or_unlinked_activities":len(unlinked),
        "unplanned_or_unlinked_minutes":rd(fsum(a["duration_s"] for a in unlinked)/60),
        "duration_ratio_pct":rd(100*total/(planned*60)) if complete and planned>0 else None,
        "session_outcomes":detail,"note":"Estados de realización declarados y enlaces explícitos. El tiempo no mide cumplimiento de intensidad; una actividad sin enlace no se considera definitivamente extra."}

def indicators(a):
    """No comparison of heterogeneous channel load, no readiness score."""
    out={"source":"phase5","descriptive_changes":a["changes"],
         "power_record_changes":a["record_changes_30_vs_30"],"power_record_interpretation":"observed_not_capacity",
         "hrv_change_pct_if_comparable":a["decision"].get("hrv_change_pct_if_comparable"),
         "readiness_score":None,"can_authorize_progression":False}
    return out

def native_indicators(report):
    # Native histogram samples cannot be treated as coverage of time or metabolic strain.
    return {"source":"phase6_native_summary","descriptive_windows":{k:{"observed_duration_s":v["observed_duration_s"],
        "observed_sessions":v["observed_sessions"],"stored_np_tss":v["tss_from_stored_np_historical_ftp"],
        "power_sample_counts":v["power_histogram_classification"],"hr_sample_counts":v["hr_histogram_classification"]} for k,v in report["native_windows"].items()},
        "power_record_changes":None,"hrv_change_pct_if_comparable":None,
        "readiness_score":None,"can_authorize_progression":False}

def review_context(context,today):
    c=obj(context or {},"context")
    wb=obj(c.get("wellbeing",{}),"wellbeing")
    values={k:integer(wb[k],k,minimum=1,maximum=5) for k in ("sleep","legs","stress","motivation") if wb.get(k) is not None}
    h=obj(c["hrv"] if c.get("hrv") is not None else {},"hrv")
    comparable=boolean(h.get("same_protocol",False),"hrv.same_protocol")
    current=optional_number(h.get("rmssd_ms"),"rmssd_ms",minimum=1e-9,maximum=1000)
    baseline=optional_number(h.get("baseline_rmssd_ms"),"baseline_rmssd_ms",minimum=1e-9,maximum=1000)
    current_context=c.get("date")==today.isoformat()
    return {"date_is_current":current_context,"symptoms":c.get("symptoms","unknown") if current_context else "unknown",
        "wellbeing":values if current_context else {},"hrv_change_pct_if_comparable":rd(100*(current-baseline)/baseline) if current_context and comparable and current is not None and baseline is not None else None,
        "interpretation":"Contexto autodeclarado, no diagnóstico ni cálculo de preparación"}

def adapt(today,previous,review,planning,activities,day_states,metrics,context,run_planner):
    p,r,action,adherence=review_adherence(previous,review,today,activities,day_states)
    # Validate all planning constraints using the unchanged phase 7 module.
    base=run_planner(planning)
    recovery=review_context(context,today)
    blockers=[]
    def block(code):
        if code not in blockers:blockers.append(code)
    if not p["confirmed"]:block("previous_plan_not_confirmed")
    if not adherence["calendar_complete"]:block("review_week_not_verified")
    if not adherence["planned_sessions"]:block("no_previous_sessions_use_initial_planner")
    if adherence["outcome_counts"]["unknown"]:block("unresolved_session_outcomes")
    if adherence["outcome_counts"]["partial"]+adherence["outcome_counts"]["skipped"] and not boolean(r.get("missed_reviewed",False),"missed_reviewed"):
        block("missed_or_partial_sessions_require_review")
    if adherence["unplanned_or_unlinked_activities"] and not boolean(r.get("unplanned_reviewed",False),"unplanned_reviewed"):
        block("unlinked_activities_require_review")
    if not boolean(r.get("other_load_reviewed",False),"other_load_reviewed"):block("other_load_requires_review")
    if not boolean(r.get("calendar_changes_reviewed",False),"calendar_changes_reviewed"):block("calendar_changes_require_review")
    if action=="unknown":block("decision_not_confirmed")
    reviewed=exact_int(r["reviewed_cap_minutes"],"reviewed_cap_minutes") if r.get("reviewed_cap_minutes") is not None else None
    actual=adherence["verified_actual_whole_minutes"]
    prior=adherence["planned_minutes"]
    ceiling=min(actual,prior) if actual is not None else None
    from cycling_planner.periodization import progression_cap
    progression_ceiling=progression_cap(prior,actual,base,adherence,recovery,planning,today)
    if action=="consider_progression" and (progression_ceiling is None or reviewed is None
            or not prior<reviewed<=progression_ceiling):
        block("automatic_progression_disabled")
        block("reviewed_progression_not_supported")
    if ceiling is not None and ceiling<20:block("insufficient_verified_volume")
    if action=="reduce" and (reviewed is None or ceiling is None or reviewed>=ceiling):
        block("explicit_lower_reviewed_cap_required")
    if action=="maintain" and reviewed is not None and ceiling is not None and reviewed>ceiling:
        block("reviewed_cap_exceeds_nonprogression_ceiling")
    for code in base["blockers"]:block("planner:"+code)
    cap=None;draft=None;final_budget=None;reasons=[]
    old_avail=p["weekly_availability_minutes"]
    new_avail=planning.get("availability",{}).get("weekly_minutes")
    avail_delta=new_avail-old_avail if old_avail is not None and type(new_avail) is int else None
    if actual is not None and actual<prior:
        reasons.append({"code":"OBSERVED_VOLUME_BELOW_PLAN","message":"El volumen realmente verificado fue menor que el previsto; el techo de revisión disminuye sin recuperar sesiones.","source_ids":["REF-042","REF-051"]})
    if adherence["unplanned_or_unlinked_activities"]:
        reasons.append({"code":"UNLINKED_ACTIVITY","message":"Hay registros sin vínculo explícito; no se confunden con sesiones programadas ni se descartan de la exposición observada.","source_ids":["REF-051"]})
    if recovery["hrv_change_pct_if_comparable"] is not None:
        reasons.append({"code":"HRV_CONTEXT_ONLY","message":"El cambio de HRV es descriptivo y no determina por sí solo si se debe progresar o descansar.","source_ids":["REF-061","REF-063"]})
    if ceiling is not None and action!="consider_progression":
        reasons.append({"code":"NO_MAKEUP","message":"No se recuperan sesiones omitidas ni se eleva el volumen sobre lo programado o lo realmente verificado.","source_ids":["REF-042","REF-051"]})
    if action=="consider_progression":
        reasons.append({"code":"PROGRESSION_REVIEW_ONLY","message":"Solo se puede revisar un aumento suave respecto al plan anterior, con un límite explícito que no supere lo ya realizado ni el menor volumen verificado. No se aumenta la intensidad.","source_ids":["REF-037","REF-042","REF-063"]})
    if avail_delta is not None and avail_delta<0:
        reasons.append({"code":"AVAILABILITY_REDUCED","message":"Se detectó menos disponibilidad semanal declarada; el planificador aplica el nuevo límite y conserva las sesiones existentes.","source_ids":[]})
    if not blockers:
        cap=reviewed if action=="consider_progression" else min(ceiling,reviewed if reviewed is not None else ceiling)
        # Preserve event/taper review and any stricter human limit from phase 7.
        modified=deepcopy(planning)
        old=modified.get("reviewed_weekly_cap_minutes")
        modified["reviewed_weekly_cap_minutes"]=min(cap,old) if old is not None else cap
        revised=run_planner(modified)
        if revised["status"]!="draft_for_human_review":
            for code in revised["blockers"]:block("revised_planner:"+code)
        else:
            assert revised["budget"]["cap_minutes"]<=cap
            assert revised["draft_minutes"]+revised["budget"]["existing_minutes"]+revised["budget"]["race_minutes"]<=cap
            draft=revised["draft"]
            final_budget=revised["budget"]
            cap=final_budget["cap_minutes"]
    if blockers:cap=None;draft=None
    status="draft_for_human_review" if draft is not None else "review_required"
    mode="no_new_draft" if draft is None else "reduce_or_lower_constraints" if cap<prior else "reviewed_progression_within_observed" if cap>prior else "maintain_no_increase"
    # Fingerprint of the referenced plan and revision only; not a signature/auth mechanism.
    result={"version":VERSION,"as_of":today.isoformat(),"previous_plan_id":p["id"],"previous_plan_fingerprint":digest(p),
        "status":status,"reviewed_action":action,"adaptation_mode":mode,"blockers":sorted(blockers),
        "adherence":adherence,"indicators":metrics,"recovery_context":recovery,"review_confirmation":{"recent_load_status":planning.get("recent_load_status","unknown")},"availability_change_minutes":avail_delta,
        "nonprogression_ceiling_minutes":ceiling,"reviewed_progression_ceiling_minutes":progression_ceiling,"final_budget":final_budget,"draft":draft or {"sessions":[]},
        "draft_minutes":sum(s["minutes"] for s in draft["sessions"]) if draft is not None else None,
        "total_committed_minutes":sum(s["minutes"] for s in draft["sessions"])+final_budget["existing_minutes"]+final_budget["race_minutes"] if draft is not None else None,
        "next_week_start":base["next_week_start"],"next_week_end":base["next_week_end"],
        "season":base["season"],"target":base["target"],"reasons":reasons,
        "requires_human_review":True,"automatic_save":False,"automatic_progression":False,
        "prescription_enabled":False,"readiness_score":None}
    result["revision_fingerprint"]=digest(result)
    return result

def replan(payload):
    d=obj(payload,"payload")
    if set(d)!={"analysis_input","planning","previous_plan","review"}:raise InputError("Raíz requiere analysis_input, planning, previous_plan y review")
    src=obj(d["analysis_input"],"analysis_input")
    a=analyze(src);today=iso_date(a["as_of"],"as_of")
    planning=obj(d["planning"],"planning")
    # Phase 5 ids are stable caller-provided activity IDs; values are validated by phase 5.
    return adapt(today,d["previous_plan"],d["review"],planning,a["activities"],
        {r["date"]:r["status"] for r in a["daily"]},indicators(a),src.get("context"),lambda p:plan({"analysis_input":src,"planning":p}))

def replan_native(snapshot,expected_user_id,planning,verified_days,context,previous_plan,review):
    report=build_report(snapshot,expected_user_id);today=iso_date(report["as_of"],"as_of")
    hist=native_history(report,verified_days)
    # Reconstruct a transient mapping using the exact validated stable DB ids and sort order.
    # Never use the per-request anonymized activity_0001 label as a persisted identifier.
    raw=[r for r in snapshot.get("activities",[]) if r["date"]<today.isoformat() and r["source"]!="demo"]
    raw.sort(key=lambda r:(r["date"],r["id"]))
    native=report["native_activities"]
    if len(raw)!=len(native) or any(r["date"]!=n["date"] for r,n in zip(raw,native)):
        raise InputError("No se pudo verificar el mapeo de identificadores nativos")
    rows=[{"id":str(int(r["id"])),"date":n["date"],"duration_s":n["duration_s"]} for r,n in zip(raw,native)]
    return adapt(today,previous_plan,review,obj(planning,"planning"),rows,{r["date"]:r["status"] for r in hist},
        native_indicators(report),context,lambda p:plan_native(snapshot,expected_user_id,p,verified_days,context))
