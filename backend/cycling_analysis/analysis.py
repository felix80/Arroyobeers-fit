"""Descriptive analysis. Input adapter, data completeness and athlete privacy are caller responsibilities."""
from datetime import timedelta
from collections import Counter, defaultdict
from math import fsum
from cycling_engine.metrics import (InputError, obj, arr, integer, number, optional_number, boolean,
    iso_date, rd, calculate_activity, hr_zones, load_history, durability)
from cycling_engine.engine import assess_profile, check_context

VERSION="0.2.0"
DISCIPLINES={"road","mtb_marathon","mtb_xco","mtb_other","indoor","gravel","other"}
DURATIONS=(5,15,30,60,180,300,600,1200,1800,3600)
METRICS={"power_tss":"TSS","reported_power_tss":"TSS","edwards_trimp":"AU","srpe_load":"AU","work_kj":"kJ"}
WINDOWS={"last_7":(7,0),"previous_7":(7,7),"last_30":(30,0),"previous_30":(30,30),"last_90":(90,0)}
DAY=timedelta(days=1)

def label(v,n):
    if not isinstance(v,str) or not v.strip() or len(v)>200:raise InputError(n+": texto no vacío de hasta 200 caracteres")
    return v

def observed_peaks(samples, durations=DURATIONS):
    """Best rolling mean in each valid contiguous run. Null breaks all windows."""
    if samples is None:return {}
    best={}
    for n in durations:
        if n>len(samples):continue
        run=0;total=0.;peak=None;start=None;valid=0
        for i,v in enumerate(samples):
            if v is None:
                run=0;total=0.;continue
            run+=1;total+=v
            if run>n:total-=samples[i-n]
            if run>=n:
                valid+=1
                if peak is None or total>peak:
                    peak=total;start=i-n+1
        if peak is not None:best[n]={"w":peak/n,"start_s":start,"valid_windows":valid}
    return best

def prepare(row,start,end):
    r=obj(row,"activity")
    sid=label(r.get("id"),"activity.id")
    d=iso_date(r.get("date"),"activity.date")
    if not start<=d<=end:raise InputError("actividad fuera de la ventana de 90 días cerrados")
    discipline=r.get("discipline")
    if not isinstance(discipline,str) or discipline not in DISCIPLINES:raise InputError("activity.discipline inválida")
    m=calculate_activity(r)
    psource=r.get("power_source_id")
    if psource is not None:psource=label(psource,"power_source_id")
    if r.get("power_w_1hz") is not None and psource is None:
        # Valid descriptive metrics, but no cross-activity comparison of unidentified sensors.
        peaks={}
    else:peaks=observed_peaks(r.get("power_w_1hz"))
    hdist=None
    h=r.get("hr_thresholds_at_session")
    if h is not None:
        z=hr_zones(r.get("hr_max_bpm_at_session") if r.get("hrmax_confirmed_at_session") else None,h)
        hs=r.get("hr_bpm_1hz")
        if z["status"]=="confirmed" and hs is not None and m["coverage"]["hr_seconds"]==m["duration_s"]:
            if not r.get("hrmax_confirmed_at_session") or max(hs)<=r["hr_max_bpm_at_session"]:
                b=Counter("D1" if v<z["lt1_bpm"] else "D2" if v<z["lt2_bpm"] else "D3" for v in hs)
                hdist={k:b[k] for k in ("D1","D2","D3")}
    return {"id":sid,"date":d,"discipline":discipline,"power_source_id":psource,
        "duration_s":m["duration_s"],"distance_km":optional_number(r.get("distance_km"),"distance_km",maximum=5000),
        "ascent_m":optional_number(r.get("ascent_m"),"ascent_m",maximum=100000),
        "metrics":m,"peaks":peaks,"hr_domains":hdist}

def daily_metric(rows,key):
    vals=[r["metrics"][key]["value"] for r in rows if r["metrics"][key]["value"] is not None]
    out={"observed_sum":rd(fsum(vals)) if vals else None,"sessions_with_metric":len(vals),"sessions":len(rows)}
    if key=="reported_power_tss":
        groups=defaultdict(list)
        for r in rows:
            m=r["metrics"][key]
            if m["value"] is not None:groups[m["provider"]].append(m["value"])
        out["by_provider"]={k:rd(fsum(v)) for k,v in sorted(groups.items())}
        if len(groups)>1:out["observed_sum"]=None
    return out

def period(rows,states,start,end):
    nd=(end-start).days+1
    counts=Counter(states.get(start+timedelta(days=i),"unknown") for i in range(nd))
    complete=counts["unknown"]==0
    duration=sum(r["duration_s"] for r in rows)
    # A rest-only complete period is 0 for duration and loads. Other missing metrics remain null.
    loads={}
    for key,unit in METRICS.items():
        val=daily_metric(rows,key)
        val["unit"]=unit
        val["complete_total"]= (val["observed_sum"] if rows else 0) if complete and val["sessions_with_metric"]==len(rows) else None
        if key=="reported_power_tss":
            providers=sorted({r["metrics"][key]["provider"] for r in rows if r["metrics"][key]["value"] is not None})
            val["providers"]=providers
            if len(providers)>1:
                val["complete_total"]=None;val["observed_sum"]=None
                # by_provider already calculated in daily_metric
        loads[key]=val
    ds={}
    for disc in sorted({r["discipline"] for r in rows}):
        rr=[r for r in rows if r["discipline"]==disc]
        ds[disc]={"sessions":len(rr),"observed_duration_s":sum(r["duration_s"] for r in rr),
                  "max_session_duration_s":max(r["duration_s"] for r in rr)}
    bins={}
    for method in ("power_ftp","hrmax_edwards","hr_two_thresholds"):
        b=Counter();seconds=0;count=0
        for r in rows:
            m=r["metrics"]
            vals=(m["power_zone_seconds"]["values"] if method=="power_ftp" else
                m["edwards_trimp"].get("zone_seconds") if method=="hrmax_edwards" else r["hr_domains"])
            if vals is not None:b.update(vals);seconds+=sum(vals.values());count+=1
        bins[method]={"zone_seconds":dict(sorted(b.items())) if count else None,
            "share_of_classified_time_pct":{k:rd(100*v/seconds) for k,v in sorted(b.items())} if seconds else None,
            "classified_seconds":seconds,"classified_sessions":count,
            "fraction_of_observed_time":rd(seconds/duration) if duration else None,
            "complete_coverage":complete and seconds==duration and duration>0}
    coverage={key:sum(r["metrics"]["coverage"][key] for r in rows) for key in ("power_seconds","hr_seconds")}
    return {"start":start.isoformat(),"end":end.isoformat(),"calendar_days":nd,"day_status_counts":{k:counts[k] for k in ("complete","rest","unknown")},
            "calendar_complete":complete,"observed_sessions":len(rows),"observed_duration_s":duration,
            "complete_duration_s":duration if complete else None,"coverage_seconds":coverage,
            "coverage_fraction_of_observed_time":{k:rd(v/duration) if duration else None for k,v in coverage.items()},
            "loads":loads,"disciplines":ds,"intensity":bins}

def pct(a,b):
    return rd(100*(a-b)/b) if a is not None and b is not None and b>0 else None

def compare(a,b):
    out={"duration_change_pct":pct(a["complete_duration_s"],b["complete_duration_s"]),"loads":{}}
    for key in METRICS:
        x=a["loads"][key];y=b["loads"][key]
        comparable=key!="reported_power_tss" or x.get("providers")==y.get("providers")
        out["loads"][key]={"absolute_change":rd(x["complete_total"]-y["complete_total"]) if comparable and x["complete_total"] is not None and y["complete_total"] is not None else None,
            "change_pct":pct(x["complete_total"],y["complete_total"]) if comparable else None}
    out["note"]="Cambios descriptivos de ventanas cerradas; no son adaptación, riesgo de lesión ni diagnóstico. Porcentaje omitido si la base es cero o desconocida."
    return out

def profile(rows):
    groups=defaultdict(list)
    for r in rows:
        if r["peaks"]:groups[(r["discipline"],r["power_source_id"])].append(r)
    result=[]
    for (disc,sensor),rr in sorted(groups.items()):
        records={}
        for n in DURATIONS:
            eligible=[r for r in rr if n in r["peaks"]]
            if not eligible:continue
            best=min(eligible,key=lambda r:(-r["peaks"][n]["w"],r["date"],r["id"]))
            p=best["peaks"][n]
            records[str(n)]={"w":rd(p["w"]),"activity_id":best["id"],"date":best["date"].isoformat(),"start_s":p["start_s"],
                "eligible_sessions":len(eligible),"valid_windows":sum(r["peaks"][n]["valid_windows"] for r in eligible)}
        result.append({"discipline":disc,"power_source_id":sensor,"records":records})
    return result

def compare_profiles(a,b):
    prior={(g["discipline"],g["power_source_id"]):g for g in b}
    out=[]
    for g in a:
        old=prior.get((g["discipline"],g["power_source_id"]))
        if old is None:continue
        changes={}
        for dur,new in g["records"].items():
            prev=old["records"].get(dur)
            if prev is None:continue
            changes[dur]={"recent_w":new["w"],"previous_w":prev["w"],"observed_change_pct":pct(new["w"],prev["w"]),
                "recent_eligible_sessions":new["eligible_sessions"],"previous_eligible_sessions":prev["eligible_sessions"]}
        if changes:out.append({"discipline":g["discipline"],"power_source_id":g["power_source_id"],"changes":changes})
    return out

def event_review(event,as_of,rows,period30):
    if event is None:return None
    e=obj(event,"event")
    d=iso_date(e.get("date"),"event.date")
    disc=e.get("discipline")
    if not isinstance(disc,str) or disc not in DISCIPLINES:raise InputError("event.discipline inválida")
    distance=optional_number(e.get("distance_km"),"event.distance_km",minimum=1e-9,maximum=5000)
    ascent=optional_number(e.get("ascent_m"),"event.ascent_m",maximum=100000)
    rr=[r for r in rows if r["discipline"]==disc]
    days=(d-as_of).days
    return {"date":d.isoformat(),"discipline":disc,"days_until":days,"distance_km":distance,"ascent_m":ascent,
            "status":"past" if days<0 else "race_day" if days==0 else "review_taper_window" if days<=21 else "upcoming",
            "specificity_last_30":{"observed_matching_sessions":len(rr),"observed_matching_duration_s":sum(r["duration_s"] for r in rr),
                "longest_matching_session_s":max((r["duration_s"] for r in rr),default=None),
                "max_observed_matching_distance_km":max((r["distance_km"] for r in rr if r["distance_km"] is not None),default=None),
                "max_observed_matching_ascent_m":max((r["ascent_m"] for r in rr if r["ascent_m"] is not None),default=None),
                "calendar_complete":period30["calendar_complete"]},
            "readiness":"not_estimated","source_ids":["REF-046","REF-037","REF-082"],
            "note":"Exposición observada, no requisitos mínimos, equivalencia de recorrido, predicción de tiempo o garantía de preparación. Ventana de revisión de 21 días es operativa."}

def analyze(data):
    data=obj(data,"payload")
    if set(data)-{"as_of","athlete","activities","days","context","events","durability"}:raise InputError("campos raíz desconocidos")
    # as_of is the decision date. Last complete calendar day is always yesterday.
    as_of=iso_date(data.get("as_of"),"as_of")
    try:end=as_of-DAY;start=end-timedelta(days=89)
    except OverflowError as e:raise InputError("fecha demasiado antigua") from e
    states={}
    for row in arr(data.get("days",[]),"days"):
        r=obj(row,"days[]");d=iso_date(r.get("date"),"day.date");s=r.get("status")
        if not start<=d<=end or d in states:raise InputError("día duplicado o fuera de la ventana de 90 días")
        if s not in ("complete","rest","unknown"):raise InputError("status diario inválido")
        states[d]=s
    activities=arr(data.get("activities",[]),"activities")
    if len(activities)>1000:raise InputError("máximo 1000 actividades por análisis")
    for r in activities:obj(r,"activity")
    if sum(len(r.get(k,[])) for r in activities for k in ("power_w_1hz","hr_bpm_1hz") if isinstance(r.get(k),list))>2_000_000:
        raise InputError("límite operativo de 2 millones de muestras de canales por petición")
    rows=[];ids=set();byday=defaultdict(list)
    for r in activities:
        row=prepare(r,start,end)
        if row["id"] in ids:raise InputError("id de actividad duplicado")
        if states.get(row["date"])=="rest":raise InputError("día de descanso con actividad")
        ids.add(row["id"]);rows.append(row);byday[row["date"]].append(row)
    for d,s in states.items():
        if s=="complete" and not byday[d]:raise InputError("día complete sin actividades; use rest si está verificado")
    rows.sort(key=lambda r:(r["date"],r["id"]))
    intervals={};subsets={}
    for key,(n,offset) in WINDOWS.items():
        right=end-timedelta(days=offset);left=right-timedelta(days=n-1)
        subset=[r for r in rows if left<=r["date"]<=right];subsets[key]=subset
        intervals[key]=period(subset,states,left,right)
    pfs={k:profile(subsets[k]) for k in ("last_30","previous_30","last_90")}
    # Power-TSS only (no provider or HR conversion). Completeness per day explicit.
    daily=[];powerdays=[]
    for i in range(90):
        d=start+timedelta(days=i);rr=byday[d];s=states.get(d,"unknown")
        vals={k:daily_metric(rr,k) for k in METRICS}
        daily.append({"date":d.isoformat(),"status":s,"observed_sessions":len(rr),
                      "observed_duration_s":sum(r["duration_s"] for r in rr),"metrics":vals})
        tss=vals["power_tss"];known=s=="rest" or (s=="complete" and tss["sessions_with_metric"]==len(rr))
        powerdays.append({"date":d.isoformat(),"status":"rest" if s=="rest" else "complete" if known else "unknown",
                          "metric":"power_tss","power_tss":0 if s=="rest" else tss["observed_sum"] if known else None})
    history=load_history({"start":start.isoformat(),"end":end.isoformat(),"days":powerdays})
    athlete=assess_profile(data["athlete"]) if data.get("athlete") is not None else None
    c=data.get("context")
    if c is not None:
        c=dict(obj(c,"context"))
        if c.get("date",as_of.isoformat())!=as_of.isoformat():raise InputError("context.date no coincide con as_of")
        if "event" in c:raise InputError("use events para las competiciones")
        c["date"]=as_of.isoformat()
    events=[event_review(e,as_of,subsets["last_30"],intervals["last_30"]) for e in arr(data.get("events",[]),"events")]
    events.sort(key=lambda e:e["date"])
    upcoming=next((e for e in events if e["days_until"]>=0),None)
    if c is not None and upcoming is not None and upcoming["discipline"] in {"road","mtb_marathon","mtb_xco","indoor"}:
        c["event"]={"date":upcoming["date"],"discipline":upcoming["discipline"]}
    decision=check_context(c,athlete,history if history["last_7_days_tss"] is not None else None)
    if c is not None and history["last_7_days_tss"] is None:decision["recent_power_load_status"]="unavailable_or_incomplete; manual review does not validate TSS"
    if c is not None and upcoming is not None and upcoming["days_until"]==0 and "race_day" not in decision["blockers"]:
        decision["blockers"].append("race_day")
        decision["manual_review_eligible"]=False;decision["status"]="blocked_or_review"
    r30=intervals["last_30"]
    findings=[]
    def f(code,message,refs):findings.append({"code":code,"message":message,"source_ids":refs})
    if not r30["calendar_complete"]:f("HISTORY_GAP","Faltan días verificados; interpretar solo exposición registrada.",["REF-042","REF-051"])
    if not pfs["last_30"]:f("NO_RECENT_POWER_PROFILE","Sin curvas de potencia recientes con sensor identificado; no inferir vatios a partir de FC.",["REF-037","REF-074"])
    else:f("OBSERVED_RECORDS","Consultar máximos observados por duración y sensor. No demuestran capacidad máxima ni debilidad cuando faltan esfuerzos.",["REF-037"])
    if not any(r30["intensity"][k]["classified_seconds"] for k in ("power_ftp","hr_two_thresholds","hrmax_edwards")):f("NO_INTENSITY_CLASSIFICATION","Faltan muestras continuas o calibraciones históricas; no etiquetar distribución polarizada/piramidal.",["REF-054","REF-072"])
    if upcoming is not None and upcoming["specificity_last_30"]["observed_matching_sessions"]==0:f("SPECIFICITY_NOT_OBSERVED","No se registraron sesiones de la categoría exacta del próximo evento; revisar clasificación y entrenamiento cruzado.",["REF-037"])
    dur=[durability(d) for d in arr(data.get("durability",[]),"durability")]
    return {"version":VERSION,"mode":"descriptive_research_prototype","as_of":as_of.isoformat(),"last_closed_date":end.isoformat(),
            "profile":athlete,"windows":intervals,"changes":{"7_vs_7":compare(intervals["last_7"],intervals["previous_7"]),
                "30_vs_30":compare(r30,intervals["previous_30"])},
            "daily":daily,"activities":[{k:(r[k].isoformat() if k=="date" else r[k]) for k in ("id","date","discipline","power_source_id","duration_s","distance_km","ascent_m","metrics","hr_domains")} for r in rows],"power_load_model":history,"power_records":pfs,"record_changes_30_vs_30":compare_profiles(pfs["last_30"],pfs["previous_30"]),
            "record_note":"Récords observados de medias móviles en segmentos sin huecos. Comparaciones por disciplina y sensor; oportunidades de esfuerzo, calibración y condiciones pueden cambiar. No estiman FTP, CP, W′ o capacidad máxima.",
            "durability":dur,"events":events,"next_event":upcoming,"findings":findings,"decision":decision,
            "prescription_enabled":False,"readiness_score":None}
