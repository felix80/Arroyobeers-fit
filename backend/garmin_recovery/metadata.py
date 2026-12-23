"""Private FIT metadata audit. Configurations are candidates, never attestations."""
from collections import Counter
import hashlib,hmac,json
from io import BytesIO
from pathlib import Path
from secrets import token_bytes
from datetime import datetime
import fitdecode
from garmin_ingest.fit_reader import check_fit,FitRejected
from garmin_ingest.store import owner
from cycling_engine.metrics import InputError,number

def safe_number(v,lo,hi):
    if v is None:return None
    try:return number(v,"metadata",minimum=lo,maximum=hi)
    except InputError:return None

def single(values):
    distinct=set(v for v in values if v is not None)
    return {"value":next(iter(distinct)) if len(distinct)==1 else None,"status":"recorded_candidate" if len(distinct)==1 else "conflicting" if distinct else "missing"}

def extract_fit_metadata(raw,expected_user_id,pseudonym_key):
    uid=owner(expected_user_id)
    if not isinstance(pseudonym_key,bytes) or len(pseudonym_key)!=32:raise InputError("external 32-byte pseudonym key required")
    check_fit(raw)
    candidates={k:[] for k in ("configured_ftp_w","session_threshold_power_w","configured_hrmax_bpm","configured_threshold_hr_bpm","profile_mass_kg","profile_resting_hr_bpm","profile_biking_hrmax_bpm")}
    sensors={"power":set(),"hr":set()};unknown_sensors=Counter();sports=[];rr_count=0;rr_missing=0;rr_messages=0;files=[];sessions=0
    def add(k,v,lo,hi):candidates[k].append(safe_number(v,lo,hi))
    try:
        with fitdecode.FitReader(BytesIO(raw),check_crc=fitdecode.CrcCheck.RAISE,error_handling=fitdecode.ErrorHandling.RAISE) as reader:
            for f in reader:
                if not isinstance(f,fitdecode.FitDataMessage):continue
                def g(k):return f.get_value(k,fallback=None)
                if f.name=="file_id":files.append(g("type"))
                elif f.name=="session":
                    sessions+=1;sports.append((g("sport"),g("sub_sport")))
                    add("session_threshold_power_w",g("threshold_power"),1,3000)
                elif f.name=="zones_target":
                    add("configured_ftp_w",g("functional_threshold_power"),1,3000)
                    add("configured_hrmax_bpm",g("max_heart_rate"),1,300)
                    add("configured_threshold_hr_bpm",g("threshold_heart_rate"),1,300)
                elif f.name=="user_profile":
                    add("profile_mass_kg",g("weight"),20,350)
                    add("profile_resting_hr_bpm",g("resting_heart_rate"),1,300)
                    add("profile_biking_hrmax_bpm",g("default_max_biking_heart_rate"),1,300)
                elif f.name=="device_info":
                    src,typ=g("source_type"),g("device_type")
                    kind="power" if typ=="bike_power" else "hr" if typ=="heart_rate" else None
                    if kind is None or src not in ("antplus","bluetooth_low_energy"):continue
                    serial=g("serial_number");manufacturer=g("manufacturer");product=g("product")
                    if type(serial) is int and serial>0 and manufacturer is not None and product is not None:
                        identity=[src,typ,manufacturer,product,serial]
                    elif src=="antplus" and type(g("ant_device_number")) is int and g("ant_device_number")>0 and g("ant_transmission_type") is not None and g("ant_network") is not None:
                        identity=[src,typ,g("ant_device_number"),g("ant_transmission_type"),g("ant_network")]
                    else:unknown_sensors[kind]+=1;continue
                    digest=hmac.new(pseudonym_key,json.dumps([uid,identity],separators=(",",":"),default=str).encode(),hashlib.sha256).hexdigest()
                    sensors[kind].add(digest)
                elif f.name=="hrv":
                    rr_messages+=1;vals=g("time");vals=vals if isinstance(vals,(tuple,list)) else [vals]
                    for v in vals:
                        # FIT 'time' here is in seconds; no chronology or artifact correction inferred.
                        if safe_number(v,.15,5) is not None:rr_count+=1
                        else:rr_missing+=1
    except Exception as e:raise FitRejected("metadata decoding rejected") from e
    if len(files)!=1 or files[0] not in ("activity",4) or sessions!=1 or sports[0][0] not in ("cycling",2):raise FitRejected("only single cycling activity")
    fields={k:single(v) for k,v in candidates.items()}
    f1=fields["configured_ftp_w"]["value"];f2=fields["session_threshold_power_w"]["value"]
    ftp_agreement=None if f1 is None or f2 is None else f1==f2
    sport,sub=sports[0]
    discipline={"indoor_cycling":"indoor","virtual_activity":"indoor","road":"road","mountain":"mtb_other","mountain_biking":"mtb_other","gravel_cycling":"gravel","cyclocross":"other",6:"indoor",7:"road",8:"mtb_other",58:"indoor"}.get(sub,"other")
    out={}
    for k,v in sensors.items():
        out[k]={"candidates":sorted(v),"unidentified_messages":unknown_sensors[k],
            "status":"multiple_candidates" if len(v)>1 else "single_candidate" if len(v)==1 and not unknown_sensors[k] else "ambiguous_or_missing","source_confirmed":False}
    return {"fit_sha256":hashlib.sha256(raw).hexdigest(),"recorded_config":fields,"ftp_fields_agree":ftp_agreement,
        "device_candidates":out,"discipline_candidate":discipline,"sport_profile_reviewed":False,
        "exercise_rr":{"messages":rr_messages,"plausible_rr_samples":rr_count,"missing_or_outside_guard":rr_missing,"not_nocturnal_hrv":True,"rmssd":None},
        "attribution_reviewed":False,"ftp_confirmed_at_session":False,"mass_confirmed_at_session":False,
        "hrmax_confirmed_at_session":False,"lt1_lt2_confirmed":False}

def run_metadata_pilot(paths):
    ps=list(paths)
    if not 1<=len(ps)<=200:raise InputError("1–200 local FITs required")
    key=token_bytes(32);results=[];seen=set()
    for path in ps:
        raw=Path(path).read_bytes();dig=hashlib.sha256(raw).hexdigest()
        if dig in seen:continue
        seen.add(dig);results.append(extract_fit_metadata(raw,1,key))
    conf={k:dict(Counter(r["recorded_config"][k]["status"] for r in results)) for k in results[0]["recorded_config"]}
    devices={k:{"statuses":dict(Counter(r["device_candidates"][k]["status"] for r in results)),
                "distinct_pseudonymous_candidates":len({v for r in results for v in r["device_candidates"][k]["candidates"]})} for k in ("power","hr")}
    return {"files":len(ps),"processed":len(results),"configuration_field_status":conf,"ftp_agreement":dict(Counter("agree" if r["ftp_fields_agree"] is True else "disagree" if r["ftp_fields_agree"] is False else "not_comparable" for r in results)),
        "device_candidates":devices,"discipline_candidates":dict(Counter(r["discipline_candidate"] for r in results)),
        "exercise_rr_files":sum(r["exercise_rr"]["messages"]>0 for r in results),"plausible_exercise_rr_samples":sum(r["exercise_rr"]["plausible_rr_samples"] for r in results),"no_sensor_attribution":True,"no_nocturnal_metrics":True}
