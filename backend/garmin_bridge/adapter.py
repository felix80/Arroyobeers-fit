"""Read-only, account-scoped adapter for the persisted Arroyobeers-Fit v0.22.0 schema."""
from datetime import timedelta
from collections import Counter
from decimal import Decimal
from math import ceil, fsum
from cycling_engine.metrics import InputError, obj, arr, integer, number, optional_number, iso_date, rd, classify_power
from cycling_analysis import analyze
from cycling_analysis.analysis import WINDOWS

VERSION="0.3.0"
FIT_DURATIONS=(5,15,30,60,300,600,1200,3600)
MEASURED={"garmin","fit"}
DAYS=("mon","tue","wed","thu","fri","sat","sun")
PZONES=tuple(f"Z{i}" for i in range(1,7))+("above_150pct",)
HZONES=("D1","D2","D3")

def owner(row,expected):
    r=obj(row,"row")
    if type(r.get("user_id")) is not int or r["user_id"]!=expected:
        raise InputError("Datos de otra cuenta o titular no verificado")
    return r

def finite_decimal(value,name,maximum):
    # Django DecimalField exported as Decimal or decimal string, never coerces booleans.
    if isinstance(value,(Decimal,str)):
        try:value=float(Decimal(value))
        except (ValueError,TypeError,ArithmeticError):raise InputError(name+": decimal inválido") from None
    return number(value,name,maximum=maximum)

def date_records(rows,uid,as_of,kind):
    out={}
    for raw in arr(rows,kind):
        r=owner(raw,uid);d=iso_date(r.get("date"),kind+".date")
        if d in out:raise InputError(kind+": fecha duplicada")
        if d>as_of:raise InputError(kind+": fecha futura")
        if kind=="ftp_history":value=integer(r.get("watts"),"watts",minimum=40,maximum=700)
        else:
            lo=integer(r.get("vt1_bpm"),"vt1_bpm",minimum=30,maximum=240)
            hi=integer(r.get("vt2_bpm"),"vt2_bpm",minimum=30,maximum=240)
            if lo>=hi:raise InputError("Umbrales FC desordenados")
            value=(lo,hi)
        out[d]=value
    return sorted(out.items())

def effective(history,d):
    return next((v for a,v in reversed(history) if a<=d),None)

def parse_hist(summary,kind,duration,exact_timer):
    """Sample counts, not seconds. Quarantine inconsistent channel without losing activity."""
    if summary is None:return None,"missing"
    try:
        s=obj(summary,kind)
        if type(s.get("version")) is not int or s["version"]!=1:raise InputError("unsupported version")
        hist=obj(s.get("histogram"),"histogram")
        lo,hi=(0,2000) if kind=="power" else (1,250)
        if len(hist)>hi-lo+1:raise InputError("invalid histogram size")
        h={}
        for k,v in hist.items():
            if not isinstance(k,str) or not k.isascii() or not k.isdecimal() or len(k)>4:raise InputError("invalid histogram key")
            b=int(k)
            if str(b)!=k or not lo<=b<=hi:raise InputError("invalid histogram key")
            h[b]=integer(v,"sample count",minimum=1,maximum=86401)
        count=integer(s.get("samples"),"samples",maximum=86401)
        if sum(h.values())!=count:raise InputError("inconsistent sample count")
        # A timestamped one-sample-per-record summary cannot prove coverage; reject
        # contradictory counts against original timer, allowing one endpoint record.
        if exact_timer and count>ceil(duration)+1:raise InputError("sample count exceeds timer")
        best={}
        if kind=="power":
            for k,v in obj(s.get("best"),"best").items():
                if k not in tuple(str(n) for n in FIT_DURATIONS):raise InputError("unsupported duration")
                n=int(k);w=number(v,"record",maximum=2000)
                if count<n or not h or not min(h)<=w<=max(h):raise InputError("inconsistent record")
                best[n]=w
        return {"hist":h,"samples":count,"best":best},"valid" if count else "empty"
    except (InputError,TypeError,ValueError,OverflowError):
        return None,"invalid_or_unsupported"

def aggregate(rows):
    exact=sum(r["duration_exact"] for r in rows)
    dur=fsum(r["duration_s"] for r in rows)
    power=Counter();hr=Counter();tracks=Counter();best={}
    vals=[]
    for r in rows:
        p=r["power"];h=r["hr"]
        if p:
            tracks["power_samples"]+=p["samples"]
            if r["ftp"] is not None:
                for w,c in p["hist"].items():power[classify_power(w,r["ftp"])]+=c
            for n,v in p["best"].items():
                if n not in best or v>best[n]["watts"]:
                    prior=best.get(n,{}).get("sessions_with_record",0)
                    best[n]={"watts":v,"date":r["date"].isoformat(),"activity":r["ref"],"sessions_with_record":prior+1}
                else:best[n]["sessions_with_record"]+=1
        if h:
            tracks["hr_samples"]+=h["samples"]
            if r["thresholds"] is not None:
                lo,hi=r["thresholds"]
                for bpm,c in h["hist"].items():hr["D1" if bpm<lo else "D2" if bpm<hi else "D3"]+=c
        if r["tss_np_ftp"] is not None:vals.append(r["tss_np_ftp"])
    def bins(counter,keys,total):
        classified=sum(counter.values())
        return {"sample_counts":{k:counter[k] for k in keys} if classified else None,
            "classified_samples":classified,"total_valid_channel_samples":total,
            "pct_of_classified_samples":{k:rd(counter[k]*100/classified) for k in keys} if classified else None,
            "pct_of_channel_samples_classified":rd(100*classified/total) if total else None,
            "time_coverage_pct":None,"unit":"sample_count"}
    return {"observed_sessions":len(rows),"observed_duration_s":rd(dur),
        "sessions_with_original_timer":exact,"sessions_with_rounded_minutes":len(rows)-exact,
        "calendar_complete":False,"verified_total_duration_s":None,
        "tss_from_stored_np_historical_ftp":{"observed_sum":rd(fsum(vals)) if vals else None,"sessions_with_value":len(vals),"sessions":len(rows),
            "complete_total":None,"method":"stored_np_confirmed_ftp_original_timer; not recalculated NP or Garmin-reported TSS"},
        "power_histogram_classification":bins(power,PZONES,tracks["power_samples"]),
        "hr_histogram_classification":bins(hr,HZONES,tracks["hr_samples"]),
        "observed_records_unidentified_sensor":{str(n):best[n] for n in sorted(best)},
        "record_sensor_comparisons_allowed":False,"trimp":None,"srpe_load":None,"work_kj":None}

def build_report(snapshot,expected_user_id):
    """expected_user_id comes from trusted server context, not a client request."""
    uid=integer(expected_user_id,"account",minimum=1,maximum=2**53-1)
    d=obj(snapshot,"snapshot")
    if set(d)-{"schema","as_of","profile","activities","ftp_history","hr_history","competitions","wellbeing"}:raise InputError("Campos raíz desconocidos")
    if d.get("schema")!="arroyobeers-v0.22.0-summary":raise InputError("Esquema no soportado")
    today=iso_date(d.get("as_of"),"as_of")
    try:start=today-timedelta(days=90);end=today-timedelta(days=1)
    except OverflowError:raise InputError("Fecha fuera de rango") from None
    p=owner(d["profile"],uid) if d.get("profile") is not None else None
    from cycling_library.modalities import native_discipline, venue_map, declared_focus
    venue_map(p)
    declared_focus(p,None)
    ftp=date_records(d.get("ftp_history",[]),uid,today,"ftp_history")
    hr=date_records(d.get("hr_history",[]),uid,today,"hr_history")
    acts=arr(d.get("activities",[]),"activities")
    if len(acts)>1000:raise InputError("Máximo 1000 actividades por análisis")
    ids=set();gids=set();digests=set();rows=[];q=Counter();excluded_today=0
    for raw in acts:
        a=owner(raw,uid);day=iso_date(a.get("date"),"activity.date")
        if day<start or day>today:raise InputError("Actividad fuera del intervalo consultado")
        ident=integer(a.get("id"),"activity.id",minimum=1,maximum=2**53-1)
        if ident in ids:raise InputError("Actividad duplicada")
        ids.add(ident)
        for key,seen in (("garmin_activity_id",gids),("file_digest",digests)):
            val=a.get(key)
            if val is not None:
                if not isinstance(val,str) or not val or len(val)>64 or val in seen:raise InputError("Identidad de actividad duplicada o inválida")
                seen.add(val)
        if day==today:excluded_today+=1;continue
        source=a.get("source")
        if source not in ("manual","demo","fit","garmin"):raise InputError("Origen de actividad desconocido")
        if source=="demo":q["demo_excluded"]+=1;continue
        exact=a.get("duration_seconds") is not None
        duration=number(a["duration_seconds"],"duration_seconds",minimum=1,maximum=86400) if exact else integer(a.get("minutes"),"minutes",minimum=1,maximum=1440)*60
        distance=optional_number(a.get("distance_km"),"distance_km",maximum=5000)
        ascent=optional_number(a.get("elevation_m"),"elevation_m",maximum=100000)
        oldftp=a.get("ftp_at_activity")
        f=integer(oldftp,"ftp_at_activity",minimum=40,maximum=700) if oldftp is not None else effective(ftp,day)
        th=effective(hr,day)
        np=optional_number(a.get("normalized_power"),"normalized_power",maximum=2000)
        ps,pc=parse_hist(a.get("power_summary"),"power",duration,exact) if source in MEASURED else (None,"not_measured")
        hs,hc=parse_hist(a.get("heart_rate_summary"),"hr",duration,exact) if source in MEASURED else (None,"not_measured")
        q["power_"+pc]+=1;q["hr_"+hc]+=1
        tss=duration/3600*(np/f)**2*100 if source in MEASURED and exact and duration>=600 and np is not None and f is not None else None
        rows.append({"sort_id":ident,"date":day,"source":source,"duration_s":duration,"duration_exact":exact,"distance_km":distance,"ascent_m":ascent,
                     "ftp":f,"thresholds":th,"power":ps,"hr":hs,"tss_np_ftp":tss,"power_status":pc,"hr_status":hc})
    rows.sort(key=lambda a:(a["date"],a["sort_id"]))
    for i,r in enumerate(rows,1):r["ref"]=f"activity_{i:04d}"
    payload={"as_of":today.isoformat(),"activities":[{"id":r["ref"],"date":r["date"].isoformat(),
        "duration_s":max(1,round(r["duration_s"])),"discipline":"other","distance_km":r["distance_km"],"ascent_m":r["ascent_m"]} for r in rows],
        "days":[]}
    context={"date":today.isoformat(),"symptoms":"unknown","recent_load_reviewed":False}
    gear={}
    if p is not None:
        for key in ("has_power","has_hr","has_trainer"):
            v=p.get(key)
            if v is not None and not isinstance(v,bool):raise InputError("Indicador de sensor inválido")
            gear[key]=v
        pref=p.get("intensity_preference","unknown")
        if pref not in ("unknown","power","heart_rate","rpe"):raise InputError("Preferencia no soportada")
        current_ftp=effective(ftp,today)
        current_hr=effective(hr,today)
        payload["athlete"]={"has_power":gear["has_power"] is True,"has_hr":gear["has_hr"] is True,
            "ftp_w":current_ftp,"ftp_confirmed":current_ftp is not None,"hrmax_confirmed":False,
            "preference":{"unknown":"auto","power":"power","heart_rate":"hr","rpe":"rpe"}[pref]}
        if current_hr is not None:
            payload["athlete"]["hr_thresholds"]={"method":"ventilatory","lt1_bpm":current_hr[0],"lt2_bpm":current_hr[1],"confirmed":True}
        if p.get("weekly_hours") is not None:context["weekly_minutes_limit"]=round(finite_decimal(p["weekly_hours"],"weekly_hours",40)*60)
        limits=obj(p.get("daily_limits",{}),"daily_limits")
        avail={}
        for day,m in limits.items():
            if not isinstance(day,str) or len(day)!=1 or day not in "0123456":raise InputError("Día de disponibilidad inválido")
            avail[DAYS[int(day)]]=integer(m,"minutes",maximum=360)
        rest=arr(p.get("rest_days",[]),"rest_days")
        for day in rest:
            n=integer(day,"rest day",maximum=6)
            if avail.get(DAYS[n],0)>0:raise InputError("Descanso incompatible con disponibilidad")
            avail[DAYS[n]]=0
        if avail:context["available_minutes_by_weekday"]=avail
    # Current wellbeing only. No automatic symmetry with workout RPE.
    wb=d.get("wellbeing")
    if wb is not None:
        w=owner(wb,uid)
        if iso_date(w.get("date"),"wellbeing.date")!=today:raise InputError("Bienestar no corresponde a la fecha de valoración")
        context["wellbeing"]={k:integer(w[k],k,minimum=1,maximum=5) for k in ("sleep","legs","stress","motivation") if w.get(k) is not None}
    payload["context"]=context
    events=[]
    for raw in arr(d.get("competitions",[]),"competitions"):
        e=owner(raw,uid);disc=e.get("discipline")
        native=native_discipline(disc)
        events.append({"date":iso_date(e.get("date"),"competition.date").isoformat(),"discipline":native,
                       "distance_km":optional_number(e.get("distance_km"),"distance_km",minimum=0.1,maximum=2000),
                       "ascent_m":optional_number(e.get("elevation_m"),"elevation_m",maximum=30000)})
    payload["events"]=events
    base=analyze(payload)
    # Native schema does not record discipline: zero matches is not evidence of no specific sessions.
    for e in base["events"]:
        e["specificity_last_30"]=None;e["specificity_status"]="discipline_not_stored"
    base["findings"]=[f for f in base["findings"] if f["code"]!="SPECIFICITY_NOT_OBSERVED"]
    native={}
    for key,(n,offset) in WINDOWS.items():
        right=end-timedelta(days=offset);left=right-timedelta(days=n-1)
        native[key]={"start":left.isoformat(),"end":right.isoformat(),**aggregate([r for r in rows if left<=r["date"]<=right])}
    native_daily=[]
    for i in range(90):
        day=start+timedelta(days=i)
        group=[r for r in rows if r["date"]==day]
        vals=[r["tss_np_ftp"] for r in group if r["tss_np_ftp"] is not None]
        native_daily.append({"date":day.isoformat(),"status":"unknown","observed_sessions":len(group),
            "observed_duration_s":rd(fsum(r["duration_s"] for r in group)),
            "observed_tss_np_ftp":rd(fsum(vals)) if vals else None,"tss_sessions":len(vals),
            "power_samples":sum(r["power"]["samples"] for r in group if r["power"]),
            "hr_samples":sum(r["hr"]["samples"] for r in group if r["hr"])})
    return {"version":VERSION,"schema":d["schema"],"as_of":today.isoformat(),
        "mode":"read_only_native_summary","native_windows":native,"native_daily":native_daily,
        "native_activities":[{"activity":r["ref"],"date":r["date"].isoformat(),"source":r["source"],
            "duration_s":r["duration_s"],"duration_original_timer":r["duration_exact"],"ftp_historical_w":r["ftp"],
            "historical_hr_thresholds_bpm":list(r["thresholds"]) if r["thresholds"] else None,
            "tss_from_stored_np_historical_ftp":rd(r["tss_np_ftp"]),"power_status":r["power_status"],"hr_status":r["hr_status"],
            "power_samples":r["power"]["samples"] if r["power"] else None,"hr_samples":r["hr"]["samples"] if r["hr"] else None} for r in rows],
        "quality":{"excluded_open_day_sessions":excluded_today,"channel_status_counts":dict(q),"declared_sensor_availability":gear,
            "calendar_completeness":"not_stored","activity_discipline":"not_stored","sensor_identity":"not_stored",
            "notes":["Los histogramas contienen recuentos de muestras, no una serie temporal ni segundos continuos verificados.",
                     "Las zonas se expresan como porcentaje de muestras clasificadas, no distribución temporal.",
                     "Los récords son observaciones agrupadas sin identidad de sensor; no se comparan como mejoras.",
                     "Los TSS derivados de NP almacenada son una vía independiente; no alimentan el CTL/ATL/TSB estricto.",
                     "No se genera TRIMP temporal, kJ, durabilidad o sRPE a partir de resúmenes sin evidencia temporal/confirmación.",
                     "El perfil actual no se usa como calibración histórica. Descanso planificado no confirma descanso realizado."]},
        "phase5_summary_only_note":"Subinforme de fase 5 limitado a duración redondeada y contexto; consultar native_windows para histogramas, récords y TSS de NP almacenada.",
        "phase5_summary_only":base,"prescription_enabled":False,"readiness_score":None}
