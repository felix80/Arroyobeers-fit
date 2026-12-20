"""Deterministic metrics. No exercise prescription or medical interpretation."""
from __future__ import annotations
from datetime import date,timedelta
from math import isfinite, fsum
from collections import deque
from typing import Any

class InputError(ValueError):
    """Invalid or inconsistent input; never silently impute."""

def number(v: Any, name: str, *, minimum: float=0, maximum: float=1e9) -> float:
    if isinstance(v,bool) or not isinstance(v,(int,float)):
        raise InputError(f"{name}: debe ser numérico")
    try:n=float(v)
    except (ValueError,TypeError,OverflowError) as e:raise InputError(f"{name}: número no válido") from e
    if not isfinite(n) or not minimum<=n<=maximum:raise InputError(f"{name}: fuera del rango de entrada")
    return n

def optional_number(v,name,**kwargs):
    return None if v is None else number(v,name,**kwargs)

def positive(v,name,maximum=1e9):
    return number(v,name,minimum=1e-9,maximum=maximum)

def integer(v,name,minimum=0,maximum=604800):
    n=number(v,name,minimum=minimum,maximum=maximum)
    if n!=int(n):raise InputError(f"{name}: se requiere un entero")
    return int(n)

def iso_date(v,name):
    if not isinstance(v,str):raise InputError(f"{name}: fecha ISO YYYY-MM-DD obligatoria")
    try:
        d=date.fromisoformat(v)
        if d.isoformat()!=v:raise ValueError
        return d
    except ValueError as exc:raise InputError(f"{name}: fecha ISO inválida") from exc

def boolean(v,name):
    if not isinstance(v,bool):raise InputError(f"{name}: debe ser booleano")
    return v

def obj(v,name):
    if not isinstance(v,dict):raise InputError(f"{name}: debe ser un objeto JSON")
    return v

def arr(v,name):
    if not isinstance(v,list):raise InputError(f"{name}: debe ser una lista")
    return v

def rd(x,n=4):
    return None if x is None else round(x,n)

def metric(value=None, unit="", status="missing", method="", refs=(), **kw):
    return dict(value=rd(value),unit=unit,status=status,method=method,source_ids=list(refs),**kw)

# Operational convention. Percentages are continuous; Z7 is not defined by a fixed FTP percentage.
POWER_LIMITS=(.55,.75,.90,1.05,1.20,1.50)
POWER_NAMES=("Recuperación","Resistencia","Tempo","Umbral (etiqueta de entrenamiento)","VO2max (etiqueta de entrenamiento)","Capacidad anaeróbica")
def power_zones(ftp):
    ftp=positive(ftp,"ftp_w",maximum=3000)
    zones=[]
    lo=0.0
    for i,hi in enumerate(POWER_LIMITS):
        zones.append(dict(zone=f"Z{i+1}",label=POWER_NAMES[i],lower_w=rd(lo*ftp),upper_w=rd(hi*ftp),lower_inclusive=(i==0),upper_inclusive=True))
        lo=hi
    zones.append(dict(zone="above_150pct",label="Por encima de 150% FTP, no clasificación automática Z7",lower_w=rd(1.5*ftp),upper_w=None,lower_inclusive=False,upper_inclusive=False))
    return dict(method="coggan_continuous_operational",ftp_w=ftp,zones=zones,neuromuscular="Z7 no se prescribe por porcentaje de FTP",status="configured_not_physiological_threshold",source_ids=["TECH-ZONES","REF-018","REF-037"])

def classify_power(w,ftp):
    for i,b in enumerate(POWER_LIMITS):
        if w<=b*ftp:return f"Z{i+1}"
    return "above_150pct"

def hr_zones(hr_max=None, measured_thresholds=None):
    if hr_max is not None: hr_max=positive(hr_max,"hr_max_bpm",maximum=300)
    if measured_thresholds is not None:
        m=obj(measured_thresholds,"hr_thresholds")
        if m.get("method") not in ("ventilatory","lactate"):raise InputError("hr_thresholds.method: ventilatory o lactate")
        h1=positive(m.get("lt1_bpm"),"hr_thresholds.lt1_bpm",maximum=300)
        h2=positive(m.get("lt2_bpm"),"hr_thresholds.lt2_bpm",maximum=300)
        if not h1<h2 or (hr_max is not None and h2>=hr_max):raise InputError("umbrales FC deben ser crecientes e inferiores a FCmáx")
        confirmed=boolean(m.get("confirmed",False),"hr_thresholds.confirmed")
        return {"method":"measured_two_thresholds","status":"confirmed" if confirmed else "provisional","lt1_bpm":h1,"lt2_bpm":h2,"zones":[{"zone":"D1","lower_bpm":0,"upper_bpm":h1,"upper_inclusive":False},{"zone":"D2","lower_bpm":h1,"upper_bpm":h2,"upper_inclusive":False},{"zone":"D3","lower_bpm":h2,"upper_bpm":hr_max,"upper_inclusive":True}],"source_ids":["REF-072","REF-073","REF-075"],"note":"Dominios fisiológicos aproximados; no equivalen a zonas FTP."}
    if hr_max is None:return {"status":"unavailable","method":None,"zones":[],"note":"No se estima FCmáx por edad.","source_ids":["REF-075"]}
    return {"method":"hrmax_EDWARDS_bands","status":"provisional_classification_only","hr_max_bpm":hr_max,"zones":[{"zone":f"H{i+1}","lower_bpm":rd((i+5)*.1*hr_max),"upper_bpm":rd((i+6)*.1*hr_max),"upper_inclusive":i==4} for i in range(5)],"note":"Bandas descriptivas para Edwards; no representan umbrales individuales y no son prescripción.","source_ids":["REF-049","REF-075"]}

def stream(v,key,duration,maxv):
    if v is None:return None,0,False
    xs=arr(v,key)
    if len(xs)!=duration:raise InputError(f"{key}: longitud debe coincidir con duration_s (1 Hz, tiempo activo)")
    vals=[None if x is None else number(x,key,maximum=maxv) for x in xs]
    known=sum(x is not None for x in vals)
    return vals,known,known==duration

def normalized_power(xs):
    """30 s arithmetic sliding window, no partial windows. Input contiguous 1 Hz."""
    q=deque();running=0.;fourth=[]
    for p in xs:
        q.append(p);running+=p
        if len(q)>30:running-=q.popleft()
        if len(q)==30:fourth.append((running/30)**4)
    if not fourth:return None
    return (fsum(fourth)/len(fourth))**.25

def calculate_activity(a):
    a=obj(a,"activity")
    dur=integer(a.get("duration_s"),"duration_s",minimum=1)
    if number(a.get("sample_interval_s",1),"sample_interval_s",minimum=0,maximum=86400)!=1:raise InputError("solo se admite 1 Hz; no hay interpolación automática")
    for field in ("power_w_1hz","hr_bpm_1hz"):
        if a.get(field) is not None and a.get("time_basis")!="active_contiguous_1hz":raise InputError("time_basis debe ser active_contiguous_1hz y no contener pausas o huecos ocultos")
    ftp=optional_number(a.get("ftp_w_at_session"),"ftp_w_at_session",minimum=1e-9,maximum=3000)
    ftp_ok=boolean(a.get("ftp_confirmed_at_session",False),"ftp_confirmed_at_session")
    if ftp_ok and ftp is None:raise InputError("FTP histórico confirmado sin valor")
    maxhr=optional_number(a.get("hr_max_bpm_at_session"),"hr_max_bpm_at_session",minimum=1e-9,maximum=300)
    hr_ok=boolean(a.get("hrmax_confirmed_at_session",False),"hrmax_confirmed_at_session")
    if hr_ok and maxhr is None:raise InputError("FCmáx histórica confirmada sin valor")
    ps,npower,pc=stream(a.get("power_w_1hz"),"power_w_1hz",dur,10000)
    hs,nhr,hc=stream(a.get("hr_bpm_1hz"),"hr_bpm_1hz",dur,300)
    # Zero power is valid. Zero HR is an invalid physiological channel observation.
    if hs is not None and any(x==0 for x in hs if x is not None):
        hs=[None if x==0 else x for x in hs];nhr=sum(x is not None for x in hs);hc=nhr==dur
    result={"duration_s":dur,"coverage":{"power_seconds":npower,"power_fraction":rd(npower/dur),"hr_seconds":nhr,"hr_fraction":rd(nhr/dur)},"notes":[]}
    refs=["TECH-NP","TECH-IF","TECH-TSS"]
    pstat="ok" if pc else "incomplete_or_missing"
    result["mean_power_w"]=metric(fsum(ps)/dur if pc else None,"W",pstat,"mean_active_1hz",["TECH-NP"])
    result["work_kj"]=metric(fsum(ps)/1000 if pc else None,"kJ",pstat,"sum_watt_seconds_div_1000",["REF-078"])
    np=None
    if pc and dur>=600:np=normalized_power(ps)
    result["np_w"]=metric(np,"W","ok" if np is not None else "too_short" if pc else pstat,"rolling_30s_fourth_power",refs)
    if pc and dur<600:result["notes"].append("NP/TSS omitidos para sesiones inferiores a 10 min (convención conservadora).")
    # Reported data are kept separate from calculated data; never reconstruct from mean or HR.
    reported=optional_number(a.get("reported_power_tss"),"reported_power_tss",maximum=1e6)
    if reported is not None and (not isinstance(a.get("reported_tss_source"),str) or not a["reported_tss_source"].strip()):raise InputError("reported_tss_source obligatorio con TSS importado")
    result["reported_power_tss"]=metric(reported,"TSS","reported_unverified" if reported is not None else "missing","imported",["TECH-TSS"],provider=a.get("reported_tss_source"))
    inf=np/ftp if np is not None and ftp_ok else None
    result["if"]=metric(inf,"ratio","ok" if inf is not None else "requires_valid_np_and_historical_ftp","np_div_ftp",refs)
    result["power_tss"]=metric(dur/3600*inf*inf*100 if inf is not None else None,"TSS","ok" if inf is not None else "requires_valid_np_and_historical_ftp","hours_if_squared_100",refs)
    if pc and ftp_ok:
        bins={f"Z{i}":0 for i in range(1,7)};bins["above_150pct"]=0
        for w in ps:bins[classify_power(w,ftp)]+=1
        result["power_zone_seconds"]={"status":"ok","method":"coggan_continuous_operational","values":bins,"source_ids":["TECH-ZONES"]}
    else:result["power_zone_seconds"]={"status":"unavailable","values":None,"method":"coggan_continuous_operational","source_ids":["TECH-ZONES"]}
    result["mean_hr_bpm"]=metric(fsum(hs)/dur if hc else None,"bpm","ok" if hc else "incomplete_or_missing","mean_active_1hz",["REF-074"])
    if hc and hr_ok and max(hs)<=maxhr:
        bins={f"H{i}":0 for i in range(1,6)};bins["below_50pct"]=0
        for h in hs:
            r=h/maxhr
            if r<.5:key="below_50pct"
            else:key=f"H{min(5,int((r+.000000000001)*10)-4)}"
            bins[key]+=1
        trimp=sum(bins[f"H{i}"]/60*i for i in range(1,6))
        result["edwards_trimp"]=metric(trimp,"AU","ok","sum_minutes_times_zone_weight",["REF-049","TECH-TRIMP"],zone_seconds=bins)
    else:
        status="observed_hr_above_confirmed_max" if hc and hr_ok and max(hs)>maxhr else "requires_complete_hr_and_confirmed_hrmax"
        result["edwards_trimp"]=metric(None,"AU",status,"sum_minutes_times_zone_weight",["REF-049","TECH-TRIMP"])
    rpe=optional_number(a.get("session_rpe_0_10"),"session_rpe_0_10",maximum=10)
    rpe_confirmed=boolean(a.get("session_rpe_confirmed",False),"session_rpe_confirmed")
    if rpe_confirmed and rpe is None:raise InputError("sRPE confirmado sin valor")
    result["srpe_load"]=metric(dur/60*rpe if rpe is not None and rpe_confirmed else None,"AU","ok" if rpe is not None and rpe_confirmed else "requires_session_rpe_0_10_confirmed","minutes_times_session_rpe",["REF-049","REF-050"])
    if ftp is not None and not ftp_ok:result["notes"].append("FTP no confirmado a fecha de sesión; IF/TSS omitidos.")
    result["notes"].append("TSS de potencia, Edwards TRIMP y sRPE son métricas distintas y no se suman ni convierten entre sí.")
    return result

def load_history(h):
    h=obj(h,"history")
    start=iso_date(h.get("start"),"history.start");end=iso_date(h.get("end"),"history.end")
    days=(end-start).days+1
    if not 1<=days<=3660:raise InputError("history: intervalo inválido o >3660 días")
    records={}
    for row in arr(h.get("days",[]),"history.days"):
        row=obj(row,"history.days[]");day=iso_date(row.get("date"),"history.days.date")
        if day in records or not start<=day<=end:raise InputError("fecha duplicada o fuera del intervalo")
        status=row.get("status")
        if status not in ("complete","rest","unknown"):raise InputError("estado diario: complete, rest, unknown")
        tss=optional_number(row.get("power_tss"),"power_tss",maximum=1e6)
        if status=="rest" and tss not in (0,None):raise InputError("día de descanso con carga no nula")
        if status=="complete" and (tss is None or row.get("metric")!="power_tss"):raise InputError("día completo exige total TSS de potencia identificado")
        if status=="unknown" and tss is not None:raise InputError("día desconocido no puede tener TSS completo")
        records[day]=0.0 if status=="rest" else tss
    seed=h.get("seed")
    if seed is not None:
        seed=obj(seed,"history.seed")
        if iso_date(seed.get("date"),"seed.date")!=start-timedelta(days=1):raise InputError("seed.date debe ser el día anterior al inicio")
        ctl=number(seed.get("ctl"),"seed.ctl",maximum=1e6);atl=number(seed.get("atl"),"seed.atl",maximum=1e6)
        if seed.get("method")!="power_tss_42_7":raise InputError("semilla debe usar power_tss_42_7")
        seed_type="user_supplied"
    else:ctl=atl=0.0;seed_type="zero_assumed_not_known"
    series=[];gap=False
    for i in range(days):
        d=start+timedelta(days=i);val=records.get(d)
        # When load unknown, TSB morning is still known if yesterday is known, but not after gap.
        tsb=ctl-atl if not gap else None
        if val is None:gap=True
        if gap:ct=at=None
        else:
            ctl=ctl+(val-ctl)/42;atl=atl+(val-atl)/7;ct=ctl;at=atl
        series.append({"date":d.isoformat(),"power_tss":rd(val),"ctl_end":rd(ct),"atl_end":rd(at),"tsb_morning":rd(tsb),"status":"gap_or_after_gap" if gap else "provisional_zero_seed" if seed is None else "user_seeded"})
    # Summaries only if every day for each full window is known.
    def window(n,offset=0):
        vals=series[max(0,days-offset-n):days-offset] if days>offset else []
        if len(vals)!=n or any(v["power_tss"] is None for v in vals):return None
        return rd(fsum(v["power_tss"] for v in vals))
    return {"method":"power_tss_42_7_discrete","source_ids":["TECH-CTL","TECH-ATL","TECH-TSB","REF-050"],"seed_status":seed_type,"days":series,"last_7_days_tss":window(7),"previous_7_days_tss":window(7,7),"note":"TSB corresponde a la mañana. No rellenar huecos con descanso. Semilla cero es supuesto y no se declara carga fisiológica real. CTL/ATL no diagnostican fatiga individual."}

def durability(d):
    d=obj(d,"durability")
    p1=positive(d.get("fresh_mean_power_w"),"fresh_mean_power_w",maximum=10000)
    p2=number(d.get("fatigued_mean_power_w"),"fatigued_mean_power_w",maximum=10000)
    s1=integer(d.get("fresh_duration_s"),"fresh_duration_s",minimum=1)
    s2=integer(d.get("fatigued_duration_s"),"fatigued_duration_s",minimum=1)
    work=positive(d.get("prior_work_kj"),"prior_work_kj",maximum=100000)
    same=boolean(d.get("conditions_comparable",False),"conditions_comparable")
    intensity=d.get("prior_intensity_description")
    if intensity is not None and not isinstance(intensity,str):raise InputError("prior_intensity_description debe ser texto")
    context_ok=bool(same and s1==s2 and intensity and intensity.strip())
    return {"drop_pct":rd(100*(p1-p2)/p1) if context_ok else None,"duration_s":s1 if s1==s2 else None,"prior_work_kj":work,"status":"descriptive_comparable" if context_ok else "not_comparable_or_missing_context","source_ids":["REF-078","REF-079","REF-080"],"note":"Pérdida descriptiva de esfuerzos ya realizados; no se prescribe nueva prueba máxima ni umbral universal."}
