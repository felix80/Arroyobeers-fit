"""Descriptive personal physiology profile, never a diagnosis or session prescription."""
from datetime import date
from math import fsum
from cycling_analysis import analyze
from cycling_engine.metrics import InputError,obj,arr,boolean,number,integer,iso_date
from garmin_bridge import build_report
VERSION="0.9.0"
REFERENCES=["P11-RPP","P11-DUR","P11-DUR-INT","P11-SUBMAX","P11-TRANSITION"]
def txt(v,n):
    if not isinstance(v,str) or not v.strip() or len(v)>150:raise InputError(n+": texto no válido")
    return v
def exact(v,n,lo=0,hi=604800):
    if type(v) is not int:raise InputError(n+": entero requerido")
    return integer(v,n,minimum=lo,maximum=hi)
def fields(d,allowed):
    if set(d)-set(allowed.split()):raise InputError("Campos desconocidos: "+str(sorted(set(d)-set(allowed.split()))))
def mean(x):return fsum(x)/len(x)
def rd(x):return round(x,4)
def stream(a,key,start,duration):
    samples=a.get(key)
    if samples is None or start+duration>len(samples):return None
    s=samples[start:start+duration]
    if len(s)!=duration or any(v is None or (key=="hr_bpm_1hz" and v==0) for v in s):return None
    return s
def sensor(a,key):
    v=a.get(key)
    return v if isinstance(v,str) and v.strip() and len(v)<=150 else None
def lookup(rows,days,aid,errors):
    a=rows.get(txt(aid,"activity_id"))
    if a is None:errors.append("activity_not_found");return None
    if days.get(a["date"])!="complete":errors.append("activity_day_not_verified")
    return a
def window(a,o,minimum=5):
    start=exact(o.get("start_s"),"start_s")
    duration=exact(o.get("duration_s"),"duration_s",minimum)
    if a and start+duration>a["duration_s"]:return start,duration,False
    return start,duration,True
def steady(s,target=None):
    avg=mean(s)
    if avg<=0:return False
    # Engineering data-quality tolerances, not physiological criteria.
    if target is not None and abs(avg-target)>target*.03:return False
    return all(abs(v-avg)<=avg*.10 for v in s)
def unique_errors(x):return sorted(set(x))
def series_result(raw,rows,days):
    q=obj(raw,"series");fields(q,"id kind protocol_id conditions_reviewed repeatability_margin margin_source observations")
    sid=txt(q.get("id"),"series.id");kind=q.get("kind")
    if kind not in ("power_test","submax_power_hr","submax_hr_only"):raise InputError("Tipo de serie inválido")
    protocol=txt(q.get("protocol_id"),"protocol_id")
    obs=arr(q.get("observations"),"observations")
    if not 1<=len(obs)<=30:raise InputError("1–30 observaciones por serie")
    errors=[];samples=[];seen=set();dates=set();keys=set()
    if not boolean(q.get("conditions_reviewed",False),"conditions_reviewed"):errors.append("cross_test_conditions_not_reviewed")
    margin=number(q["repeatability_margin"],"repeatability_margin",minimum=0.0001,maximum=1000) if q.get("repeatability_margin") is not None else None
    if margin is not None:txt(q.get("margin_source"),"margin_source")
    if kind!="power_test" and margin is not None and margin>100:raise InputError("Margen FC no válido")
    for raw_o in obs:
        o=obj(raw_o,"observation");fields(o,"activity_id start_s duration_s completed_comparably setup_id workload_id target_power_w")
        er=[];aid=txt(o.get("activity_id"),"activity_id")
        if aid in seen:raise InputError("Actividad repetida en la serie")
        seen.add(aid);a=lookup(rows,days,aid,er);start,n,valid=window(a,o,5 if kind=="power_test" else 180)
        if not valid:er.append("window_outside_activity")
        if not boolean(o.get("completed_comparably",False),"completed_comparably"):er.append("execution_not_comparable")
        setup=txt(o.get("setup_id"),"setup_id")
        result={"activity_id":aid,"date":a["date"] if a else None,"start_s":start,"duration_s":n,"value":None,"mean_power_w":None,"mean_hr_bpm":None,"errors":er}
        if a:
            if a["date"] in dates:er.append("same_day_repeat_not_independent")
            dates.add(a["date"])
            ps=sensor(a,"power_source_id");hs=sensor(a,"hr_source_id");disc=a["discipline"]
            if kind in ("power_test","submax_power_hr"):
                if not ps:er.append("power_sensor_identity_missing")
                pv=stream(a,"power_w_1hz",start,n)
                if pv is None:er.append("power_window_incomplete")
                elif mean(pv)<=0:er.append("nonpositive_effort_power")
                else:result["mean_power_w"]=rd(mean(pv))
            if kind in ("submax_power_hr","submax_hr_only"):
                if not hs:er.append("hr_sensor_identity_missing")
                hv=stream(a,"hr_bpm_1hz",start,n)
                if hv is None:er.append("hr_window_incomplete")
                else:result["mean_hr_bpm"]=rd(mean(hv))
            if kind=="power_test":
                keys.add((disc,setup,n,ps));value=result["mean_power_w"]
            elif kind=="submax_power_hr":
                target=number(o.get("target_power_w"),"target_power_w",minimum=1,maximum=1000)
                if pv is not None and not steady(pv,target):er.append("workload_not_steady_or_matched")
                keys.add((disc,setup,n,ps,hs,target));value=result["mean_hr_bpm"]
            else:
                workload=txt(o.get("workload_id"),"workload_id")
                if disc!="indoor":er.append("hr_only_requires_controlled_indoor_workload")
                keys.add((disc,setup,n,hs,workload));value=result["mean_hr_bpm"]
            if not er:result["value"]=value
        if er:errors.append("invalid_observation")
        result["errors"]=unique_errors(er);samples.append(result)
    if len(keys)!=1:errors.append("protocol_sensor_workload_or_duration_mismatch")
    if kind=="submax_power_hr":
        powers=[v["mean_power_w"] for v in samples if v["mean_power_w"] is not None]
        if len(powers)>1 and max(powers)-min(powers)>mean(powers)*.03:
            errors.append("realized_workload_difference_exceeds_prototype_tolerance")
    samples.sort(key=lambda r:(r["date"] or "",r["activity_id"]))
    out={"id":sid,"kind":kind,"protocol_id":protocol,"unit":"W" if kind=="power_test" else "bpm",
         "observations":samples,"errors":unique_errors(errors),"comparison":None,"status":"not_comparable","repeatability_margin":margin,
         "margin_source":q.get("margin_source") if margin is not None else None,"insufficient_change_is_not_equivalence":True}
    if errors:return out
    if len(samples)<2:out["status"]="insufficient_repeats";return out
    values=[s["value"] for s in samples];delta=values[-1]-values[0]
    span=(date.fromisoformat(samples[-1]["date"])-date.fromisoformat(samples[0]["date"])).days
    interpretation="descriptive_only"
    if margin is not None:
        interpretation="above_declared_margin" if delta>margin else "below_negative_declared_margin" if delta<-margin else "within_declared_margin"
    no_resolved=False
    if margin is not None and len(samples)>=4 and span>=28 and all((date.fromisoformat(b["date"])-date.fromisoformat(a["date"])).days>=7 for a,b in zip(samples,samples[1:])):
        no_resolved=max(values)-min(values)<=margin
    out.update(status="comparable_by_attestation",comparison={"first":values[0],"last":values[-1],"change_absolute":rd(delta),"change_pct":rd(100*delta/values[0]),
       "span_days":span,"interpretation":interpretation,"stable_within_declared_margin_review":no_resolved,
       "not_a_fitness_or_plateau_diagnosis":True,"note":"Margen externo declarado; no estimado ni validado por el motor. La FC no mide eficiencia mecánica ni capacidad por sí sola."})
    return out
def paired_ratio_metrics(p,h):
    """Arithmetic only, after caller checks provenance and window eligibility."""
    n=len(p)
    if n<1200 or n%2 or len(h)!=n:
        raise InputError("Ventana emparejada no válida")
    if any(v is None or v<0 for v in p) or any(v is None or v<=0 for v in h):
        raise InputError("Muestras incompletas")
    if not steady(p) or abs(mean(p[n//2:])-mean(p[:n//2]))>mean(p)*.05:
        raise InputError("Potencia no estable")
    p1,p2=mean(p[:n//2]),mean(p[n//2:]);h1,h2=mean(h[:n//2]),mean(h[n//2:])
    ef1,ef2=p1/h1,p2/h2
    return {"half_seconds":n//2,"first_power_w":rd(p1),"second_power_w":rd(p2),"first_hr_bpm":rd(h1),"second_hr_bpm":rd(h2),"first_w_per_bpm":rd(ef1),"second_w_per_bpm":rd(ef2),
            "ratio_loss_pct":rd(100*(1-ef2/ef1)),"definition":"100*(1-(P2/HR2)/(P1/HR1))","interpretation":"Positive = lower W/bpm in second half; descriptive, no universal cutoff."}

def drift_result(raw,rows,days):
    q=obj(raw,"drift");fields(q,"id activity_id start_s duration_s steady_conditions_reviewed warmup_reviewed")
    sid=txt(q.get("id"),"drift.id");errors=[];a=lookup(rows,days,q.get("activity_id"),errors)
    start,n,valid=window(a,q,1200)
    if n%2:raise InputError("Duración de desacoplamiento debe ser par")
    if not valid:errors.append("window_outside_activity")
    for key in ("steady_conditions_reviewed","warmup_reviewed"):
        if not boolean(q.get(key,False),key):errors.append(key+"_required")
    result={"id":sid,"activity_id":q["activity_id"],"status":"not_comparable","errors":errors,"metrics":None}
    if a:
        if not sensor(a,"power_source_id") or not sensor(a,"hr_source_id"):errors.append("sensor_identity_missing")
        p=stream(a,"power_w_1hz",start,n);h=stream(a,"hr_bpm_1hz",start,n)
        if p is None or h is None:errors.append("paired_stream_incomplete")
        elif not steady(p) or abs(mean(p[n//2:])-mean(p[:n//2]))>mean(p)*.05:errors.append("power_not_steady")
        if not errors:
            result.update(status="descriptive",metrics=paired_ratio_metrics(p,h))
    result["errors"]=unique_errors(errors);return result
def durability_result(raw,rows,days):
    q=obj(raw,"durability");fields(q,"id activity_id fresh_start_s fatigued_start_s duration_s comparable_efforts_reviewed fresh_condition_reviewed prior_intensity_description")
    sid=txt(q.get("id"),"durability.id");errors=[];a=lookup(rows,days,q.get("activity_id"),errors)
    n=exact(q.get("duration_s"),"duration_s",5);first=exact(q.get("fresh_start_s"),"fresh_start_s");second=exact(q.get("fatigued_start_s"),"fatigued_start_s")
    if second<first+n:errors.append("efforts_overlap_or_wrong_order")
    for key in ("comparable_efforts_reviewed","fresh_condition_reviewed"):
        if not boolean(q.get(key,False),key):errors.append(key+"_required")
    intensity=txt(q.get("prior_intensity_description"),"prior_intensity_description")
    out={"id":sid,"activity_id":q["activity_id"],"status":"not_comparable","errors":errors,"metrics":None}
    if a:
        if not sensor(a,"power_source_id"):errors.append("power_sensor_identity_missing")
        p1=stream(a,"power_w_1hz",first,n);p2=stream(a,"power_w_1hz",second,n);prior=stream(a,"power_w_1hz",0,second) if second else None
        if p1 is None or p2 is None or prior is None:errors.append("effort_or_prior_work_incomplete")
        elif mean(p1)<=0 or mean(p2)<=0:errors.append("nonpositive_effort_power")
        if not errors:
            work=fsum(prior)/1000;mass=None
            if a.get("mass_kg_at_session") is not None and boolean(a.get("mass_confirmed_at_session",False),"mass_confirmed_at_session"):
                mass=number(a["mass_kg_at_session"],"mass_kg_at_session",minimum=20,maximum=350)
            ftp=a.get("ftp_w_at_session") if a.get("ftp_confirmed_at_session") is True else None
            above=sum(v>ftp for v in prior) if ftp else None
            out.update(status="descriptive",metrics={"window_seconds":n,"fresh_w":rd(mean(p1)),"fatigued_w":rd(mean(p2)),"loss_pct":rd(100*(1-mean(p2)/mean(p1))),
            "work_before_fresh_kj":rd(fsum(prior[:first])/1000),"work_before_late_kj":rd(work),"work_between_efforts_kj":rd(fsum(prior[first+n:])/1000),
            "work_before_late_kj_per_kg":rd(work/mass) if mass else None,"prior_active_seconds":second,"prior_mean_power_w":rd(mean(prior)),
            "prior_seconds_above_historical_ftp":above,"historical_ftp_w":ftp,"prior_intensity_description":intensity,
            "note":"Trabajo antes del segundo esfuerzo incluye el primero; FTP no equivale a CP/LT2. Sin clasificación universal de durabilidad."})
    out["errors"]=unique_errors(errors);return out
def prioritise(series,drift,durability,event):
    focus={"road":["sustained_effort","endurance_and_durability"],"mtb_marathon":["sustained_effort","endurance_and_durability","variable_effort"],"mtb_xco":["short_repeated_effort","variable_effort"],"gravel":["endurance_and_durability"],"indoor":["protocol_specific_effort"]}.get(event,[])
    result=[]
    for s in series:
        c=s["comparison"]
        if c and c["stable_within_declared_margin_review"]:
            result.append({"topic":"review_unresolved_change","evidence_id":s["id"],"reason":"Repeated comparable observations within declared margin; not a plateau diagnosis."})
        elif c and s["kind"]=="power_test" and c["interpretation"]=="below_negative_declared_margin":
            result.append({"topic":"review_observed_power_decline","evidence_id":s["id"],"reason":"Check testing conditions, opportunity, fatigue and training context before modifying load."})
        elif s["status"] in ("not_comparable","insufficient_repeats"):
            result.append({"topic":"improve_comparable_data","evidence_id":s["id"],"reason":"Insufficient comparable recorded evidence."})
    if any(v["status"]=="descriptive" for v in drift):result.append({"topic":"review_power_hr_response","reason":"Descriptive ratio drift, not measured mechanical efficiency or aerobic threshold."})
    if any(v["status"]=="descriptive" for v in durability):result.append({"topic":"review_durability","reason":"Compare only similar work intensity and protocol; no universal cutoffs."})
    return {"event_discussion_topics":focus,"evidence_review_topics":result,"ranked_weaknesses":None,"training_selection_enabled":False}
def annotate_record_mass(groups,rows):
    # W/kg at the winning absolute-W record, explicitly not a relative-power maximum.
    for window in groups.values():
        for group in window:
            for rec in group["records"].values():
                row=rows[rec["activity_id"]]
                if row.get("mass_kg_at_session") is not None and boolean(row.get("mass_confirmed_at_session",False),"mass_confirmed_at_session"):
                    mass=number(row["mass_kg_at_session"],"mass_kg_at_session",minimum=20,maximum=350)
                    rec["w_per_kg_at_absolute_record"]=rd(rec["w"]/mass)
                else:rec["w_per_kg_at_absolute_record"]=None
    return groups
def evaluate(payload):
    d=obj(payload,"payload");fields(d,"analysis_input physiology_request")
    if set(d)!={"analysis_input","physiology_request"}:raise InputError("Raíz requiere analysis_input y physiology_request")
    src=obj(d["analysis_input"],"analysis_input");q=obj(d["physiology_request"],"physiology_request");fields(q,"series drift durability")
    base=analyze(src);rows={a["id"]:a for a in src.get("activities",[])};days={a["date"]:a["status"] for a in src.get("days",[])}
    groups=[]
    for key,fn in (("series",series_result),("drift",drift_result),("durability",durability_result)):
        items=arr(q.get(key,[]),key)
        if len(items)>30:raise InputError("Máximo 30 grupos por categoría")
        results=[fn(v,rows,days) for v in items];groups.append(results)
    series,drift,durability=groups
    ids=[v["id"] for group in groups for v in group]
    if len(ids)!=len(set(ids)):raise InputError("ID de evaluación duplicado")
    event=base.get("next_event");disc=event["discipline"] if event else None
    return {"version":VERSION,"as_of":base["as_of"],"status":"descriptive_profile",
      "references":REFERENCES,"observed_power_records":annotate_record_mass(base["power_records"],rows),"observed_record_changes":base["record_changes_30_vs_30"],
      "test_series":series,"drift":drift,"durability":durability,"next_event":event,"review_topics":prioritise(series,drift,durability,disc),
      "clinical_diagnosis":False,"prescription_enabled":False,"automatic_progression":False,"physiological_validation":False,
      "estimated_ftp":None,"estimated_cp":None,"estimated_vo2max":None,"estimated_w_prime":None,"readiness_score":None,
      "note":"Records observed, not necessarily maximum potential. No inferred watts from HR or speed. No physiological weakness ranking."}
def evaluate_native(snapshot,expected_user_id):
    r=build_report(snapshot,expected_user_id)
    return {"version":VERSION,"as_of":r["as_of"],"status":"summary_only_insufficient_for_physiological_comparison",
            "observed_power_records":None,"test_series":[],"drift":[],"durability":[],"training_selection_enabled":False,
            "prescription_enabled":False,"automatic_progression":False,"physiological_validation":False,
            "note":"El resumen no conserva series temporales, identidad de sensor y ventanas de prueba. No se reconstruyen a partir de histogramas."}
