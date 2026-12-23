"""Reproducible engineering checks; fictitious data only, no physiological claims."""
from copy import deepcopy
from datetime import date, timedelta
from math import fsum, isclose
from random import Random
from statistics import median

from cycling_engine.metrics import calculate_activity, load_history, InputError
from cycling_physiology.archived_metrics import measure, power_scenario, hr_scenario, session_rpe
from cycling_physiology.reviewed_power import critical_power, durability_pair
from cycling_learning.model import parse, feature, evaluate_individual
from cycling_learning.simulation import fixture
from cycling_prospective.forecast import origin_features, forecast
from cycling_planner.periodization import progression_cap

VERSION = 1

def require(test, name):
    if not test:
        raise ValueError("validation control failed: " + name)

def close(actual, expected, name, tolerance=0.00006):
    require(actual is not None and isclose(actual, expected, abs_tol=tolerance, rel_tol=1e-10), name)

def np_reference(runs):
    # Independent reference: explicitly sum every window; no rolling accumulator.
    terms = [(fsum(run[i:i+30])/30)**4 for run in runs for i in range(len(run)-29)]
    return (fsum(terms)/len(terms))**.25 if terms else None

def metric_controls():
    rng = Random(146)
    checks = 0
    cases = [([200]*3600, [140]*3600),
             ([0, 100, 200, 300, 400]*240, [90,100,120,140,160,180,200]*171+[100,120,140]),
             ([rng.randrange(0, 700) for _ in range(900)], [rng.randrange(80, 201) for _ in range(900)])]
    for p,h in cases:
        n=len(p)
        actual=calculate_activity({"duration_s":n,"time_basis":"active_contiguous_1hz",
          "power_w_1hz":p,"hr_bpm_1hz":h,"ftp_w_at_session":250,"ftp_confirmed_at_session":True,
          "hr_max_bpm_at_session":200,"hrmax_confirmed_at_session":True,
          "session_rpe_0_10":4,"session_rpe_confirmed":True})
        archive=measure({"records":[{"timestamp_utc_s":i,"power_w":v,"hr_bpm":b} for i,(v,b) in enumerate(zip(p,h))],
                         "timer_seconds":n,"timer_verified":True},[(0,n)],exact_active=True)
        np=np_reference([p])
        trimp=sum(sum(b>=cut for cut in (100,120,140,160,180)) for b in h)/60
        expected={"mean_power_w":fsum(p)/n,"work_kj":fsum(p)/1000,"np_w":np,
                  "if":np/250,"power_tss":n/3600*100*(np/250)**2,"edwards_trimp":trimp,"srpe_load":n/60*4}
        for k,v in expected.items(): close(actual[k]["value"],v,k); checks+=1
        for k,v in {"observed_work_kj":expected["work_kj"],"np_observed_w":np,
                    "mean_observed_power_w":expected["mean_power_w"]}.items():
            close(archive[k],v,k); checks+=1
        close(power_scenario(archive,250)["tss"],expected["power_tss"],"archive TSS"); checks+=1
        close(hr_scenario(archive,200)["trimp"],trimp,"archive TRIMP"); checks+=1
        close(session_rpe(n/60,4),expected["srpe_load"],"archive sRPE"); checks+=1
        require(sum(actual["power_zone_seconds"]["values"].values())==n,"zone seconds"); checks+=1
        for duration in (5,30,300,600):
            close(archive["power_duration_w"][str(duration)],max(fsum(p[i:i+duration])/duration for i in range(n-duration+1)),"peak"); checks+=1
    # True zero is observable; missing data and pauses are not a zero or a bridge.
    windows=[(0,620),(700,750)]
    records=[{"timestamp_utc_s":i,"power_w":100 if i<620 else 300,"hr_bpm":140}
             for a,b in windows for i in range(a,b) if i!=610]
    m=measure({"records":records},windows)
    close(m["np_observed_w"],np_reference([[100]*610,[100]*9,[300]*50]),"separated NP")
    require(m["power_seconds"]==669 and m["np_windows_30s"]==602 and
            m["longest_contiguous_power_s"]==610 and power_scenario(m,250) is None and
            hr_scenario(m,200) is None,"missing record and pause")
    m=measure({"records":[{"timestamp_utc_s":i,"power_w":0} for i in range(600)]},[(0,600)])
    require(m["power_complete"] and m["np_observed_w"]==0 and m["observed_work_kj"]==0,"valid zeros")
    m=measure({"records":[{"timestamp_utc_s":i,"power_w":200} for i in range(599)]},[(0,599)])
    require(m["np_observed_w"] is None,"minimum duration")
    incomplete=calculate_activity({"duration_s":600,"time_basis":"active_contiguous_1hz",
                                    "power_w_1hz":[200]*599+[None]})
    require(incomplete["np_w"]["value"] is None and incomplete["power_tss"]["value"] is None,"incomplete channel")
    return checks+5

def longitudinal_controls():
    start=date(2026,1,1)
    days=[{"date":str(start+timedelta(days=i)),"status":"complete","metric":"power_tss","power_tss":84} for i in range(50)]
    payload={"start":str(start),"end":days[-1]["date"],"days":days,
             "seed":{"date":"2025-12-31","ctl":42,"atl":21,"method":"power_tss_42_7"}}
    r=load_history(payload)
    for i,day in enumerate(r["days"],1):
        # Closed form of the declared DISCRETE recurrence, not a continuous exponential.
        close(day["ctl_end"],84+(42-84)*(41/42)**i,"CTL")
        close(day["atl_end"],84+(21-84)*(6/7)**i,"ATL")
        close(day["tsb_morning"],(42-84)*(41/42)**(i-1)-(21-84)*(6/7)**(i-1),"morning TSB")
    payload["days"][20]={"date":days[20]["date"],"status":"unknown"}
    r=load_history(payload)
    require(all(x["ctl_end"] is None and x["atl_end"] is None for x in r["days"][20:]),"unknown calendar breaks load")
    tests=[{"date":start+timedelta(days=i*3),"duration_s":t,"mean_w":240+18000/t,
            "candidate":"fictitious","discipline":"indoor","maximal_protocol_completed":True,
            "sensor_and_conditions_reviewed":True} for i,t in enumerate((180,300,600,900))]
    cp=critical_power(tests,protocol_reviewed=True)
    close(cp["cp_w"],240,"CP"); close(cp["w_prime_j"],18000,"W prime")
    require(not cp["physiological_validation"] and not cp["automatic_decision"],"CP research only")
    tests[1]["candidate"]="other"
    require(critical_power(tests,protocol_reviewed=True)["cp_w"] is None,"CP mixed sensors")
    close(durability_pair(300,270,100,1000,conditions_reviewed=True)["ratio_loss_pct"],10,"durability")
    return 156

def temporal_controls():
    p=fixture()
    _,_,loads,outcomes=parse(p,1)
    issue=date.fromisoformat(p["loads"][100]["date"])
    target=issue+timedelta(days=1)
    x,b=origin_features(target,loads,outcomes,3)
    known=[loads[target-timedelta(days=i)][1] for i in range(3,31)]
    available=sorted((d,v) for d,(k,v) in outcomes.items() if d<issue and k<=issue and v is not None)
    recent=[v for d,v in available if (issue-d).days<=3]
    require(x==[known[0],fsum(known[1:7])/6,fsum(known[7:])/21,recent[-1]],"independent features")
    require(b=={"persistence":recent[-1],"recent_median":median(recent[-7:]),"historical_median":median([v for _,v in available])},"independent baselines")
    future_l={d:(k,999) if k>issue else (k,v) for d,(k,v) in loads.items()}
    future_o={d:(k,999) if k>issue else (k,v) for d,(k,v) in outcomes.items()}
    require(origin_features(target,future_l,future_o,3)==(x,b),"future changes must not affect prospective origin")
    require(feature(issue,future_l,future_o,3)==feature(issue,loads,outcomes,3),"future changes must not affect retrospective origin")
    missing=dict(loads); d=target-timedelta(days=3); missing[d]=(issue+timedelta(days=1),100)
    require(origin_features(target,missing,outcomes,3)[0] is None,"delayed load")
    unknown=dict(loads);unknown[d]=(loads[d][0],None)
    require(origin_features(target,unknown,outcomes,3)[0] is None,"unknown load")
    for args in ({"training_owner_id":1,"consented":False},{"training_owner_id":2,"consented":True}):
        try: evaluate_individual(p,1,**args)
        except InputError: pass
        else: raise ValueError("owner or consent gate")
    p["origin"]="historical_reconstructed"
    require(evaluate_individual(p,1,training_owner_id=1,consented=True)["experimental_estimate"] is None,"reconstructed history")
    try: forecast(p,1)
    except InputError: pass
    else: raise ValueError("prospective forecast accepted reconstructed history")
    return 10

def simulation_controls():
    # Report individual metric units; no aggregate MAE across incompatible outcomes.
    cases=[]
    for i in (0,1):
        for kind in ("signal","noise","constant","short","missing","delayed","context_change","regime_change"):
            p=fixture(i,kind if kind in ("signal","noise","constant") else "signal",n=45 if kind=="short" else 180)
            issue=date.fromisoformat(p["as_of"])
            if kind=="missing":
                p["loads"][-3].update(status="unknown",value=None)
            elif kind=="delayed":
                # Delay a long block by 5 days; no invented availability.
                for row in p["loads"][30:80]:
                    row["known_on"]=str(date.fromisoformat(row["date"])+timedelta(days=5))
                p["loads"][-3].update(known_on=str(issue))
            elif kind=="context_change":
                for row in p["loads"][-28:]: row["context"]="new-sensor"
            elif kind=="regime_change":
                base=50 if i==0 else 26000
                for row in p["outcomes"][-50:]: row["value"]=2*base-row["value"]
            frozen=deepcopy(p)
            result=evaluate_individual(p,i+1,training_owner_id=i+1,consented=True)
            v=result["validation"] or {}
            estimate=result["experimental_estimate"] is not None
            require(p==frozen and not result["automatic_training_decision"] and not result["physiological_validation"],"synthetic safety and immutability")
            require(v.get("scored_origins",0)<=v.get("candidate_test_origins",0),"coverage count")
            if estimate:
                require(v["scored_origins"]>=12 and v["scored_fraction"]>=.7 and v["better_than_all_baselines_under_operational_rule"],"estimation guard")
            if kind in ("constant","short","missing","context_change","regime_change"):
                require(not estimate,"must abstain: "+kind)
            cases.append({"profile":i+1,"scenario":kind,"outcome_metric":p["outcome_metric"],
                          "status":result["status"],"estimate_available":estimate,
                          "candidate_origins":v.get("candidate_test_origins",0),"scored_origins":v.get("scored_origins",0),
                          "scored_fraction":v.get("scored_fraction",0),"model_mae":v.get("mae_model"),
                          "persistence_mae":v.get("mae_persistence"),"recent_median_mae":v.get("mae_recent_median"),
                          "historical_median_mae":v.get("mae_historical_median"),"absolute_error_p90":v.get("absolute_error_p90"),
                          "recent_guard":(v.get("recent_28_days") or {}).get("passes_recent_guard")})
    require(any(c["scenario"]=="signal" and c["estimate_available"] for c in cases),"positive control")
    return cases

def prospective_controls():
    p=fixture()
    p["origin"]="timestamped_archive"
    prior={row["date"]:row["value"] for row in p["loads"]}
    for row in p["outcomes"]:
        d=date.fromisoformat(row["date"])-timedelta(days=3)
        row["value"]=50+.1*(prior.get(str(d),60)-60)
    valid=forecast(p,1)
    require(valid["status"]=="experimental_forecast" and valid["model"] is not None,"prospective positive control")
    require(valid["not_training_decision"],"prospective safety")
    p["loads"][-3].update(status="unknown",value=None)
    require(forecast(p,1)["model"] is None,"prospective missing input")
    p["loads"][-3].update(status="complete",value=60,context="new sensor")
    require(forecast(p,1)["model"] is None,"prospective changed device")
    p["context_reviewed"]=False
    require(forecast(p,1)["model"] is None,"prospective unreviewed context")
    return 5

def planning_controls():
    today=date(2026,12,28)
    a={"status":"draft_for_human_review","season":{"weeks":[{"focus":"aerobic_foundation_review"}]},
       "closed_calendar_weeks":[{"verified":True}]*2,"budget":{"cap_minutes":150}}
    b={"planned_sessions":2,"outcome_counts":{"completed":2},"unplanned_or_unlinked_activities":0,
       "session_outcomes":[{"rescheduled":False,"linked_observed_seconds":4200,"planned_minutes":60}]*2}
    c={"symptoms":"none","wellbeing":{"sleep":4,"legs":4,"stress":4,"motivation":4}}
    d={"events":[],"existing_sessions":[]}
    require(progression_cap(120,140,a,b,c,d,today)==132,"bounded progression")
    for idx, key, value in [(0,"closed_calendar_weeks",[{"verified":False}]*2),
        (1,"unplanned_or_unlinked_activities",1),(2,"symptoms","unknown"),
        (3,"events",[{"date":"2027-01-03"}]),(3,"existing_sessions",[{}])]:
        args=deepcopy([a,b,c,d]);args[idx][key]=value
        require(progression_cap(120,140,*args,today) is None,"progression must block")
    return 6

def run():
    math=metric_controls()
    longitudinal=longitudinal_controls()
    temporal=temporal_controls()
    planning=planning_controls()
    prospective=prospective_controls()
    cases=simulation_controls()
    return {"suite_version":VERSION,"synthetic_only":True,"checks":{
        "activity_math":math,"longitudinal_math":longitudinal,"temporal_and_consent":temporal,"planning_guards":planning,"prospective_guards":prospective},
        "synthetic_cases":cases,"synthetic_case_count":len(cases),
        "physiological_validation":False,"automatic_training_decision":False}

if __name__=="__main__":
    import json
    print(json.dumps(run(),indent=2,allow_nan=False))
