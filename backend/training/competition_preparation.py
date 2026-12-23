"""Private, explicitly saved competition context, separate from the training plan."""
import base64,binascii
from datetime import timedelta
from math import isfinite
from django.utils import timezone
from django.db import transaction
from cycling_competition.route import describe,MAX_BYTES,RouteError
from cycling_competition.scenario import calculate
from .models import Activity,Competition

def binding(c):
    return {"date":str(c.date),"discipline":c.discipline,"distance_km":c.distance_km,
            "elevation_m":c.elevation_m,"route_digest":(c.route_profile or {}).get("digest")}

def current_scenario(c):
    s=c.race_scenario
    if isinstance(s,dict) and s.get("binding")==binding(c) and s.get("saved_date","")<str(c.date):
        return s
    return None

def content(c,today):
    # Exclude open day and demos. Never infer that a same-day activity is the event.
    candidates=[]
    if c.date<today:
        candidates=list(Activity.objects.filter(user_id=c.user_id,date=c.date).exclude(source="demo")
                        .order_by("pk").values("id","title","distance_km","minutes")[:50])
    s=current_scenario(c)
    return {"competition":{"id":c.pk,"title":c.title,"date":str(c.date),"discipline":c.discipline,
               "distance_km":c.distance_km,"elevation_m":c.elevation_m},
            "route":c.route_profile,"scenario":s,
            "stale_scenario_present":bool(c.race_scenario and not s),
            "can_save_scenario":c.date>today,"result_candidates":candidates,
            "automatic_training_decision":False,"workouts_modified":False}

def route_from_body(body):
    encoded=body.get("gpx_base64")
    if not isinstance(encoded,str) or not 1<=len(encoded)<=4*((MAX_BYTES+2)//3):
        raise RouteError("GPX size")
    try:raw=base64.b64decode(encoded,validate=True)
    except (binascii.Error,ValueError):raise RouteError("invalid GPX") from None
    return describe(raw)

def route_cues(route):
    if not route:return []
    assessed=route["grade_assessed_m"]
    if not assessed or route["grade_coverage_pct"]<70:
        return ["Pendientes incompletas: revisa el trazado; no se pueden inferir exigencias del terreno."]
    up=route["grade_distance_m"]["up"]+route["grade_distance_m"]["steep_up"]
    if up/assessed>=.25:
        return ["Una parte relevante de las ventanas observadas asciende. Revisa desarrollo, terreno y continuidad de las subidas antes de elegir una simulación."]
    return ["Revisa superficie, curvas, técnica y viento: un perfil de alturas no describe por sí solo la dificultad."]
    
def result(c,today,activity_id):
    if c.date>=today or type(activity_id) is not int or activity_id<=0:raise RouteError("closed event date required")
    a=Activity.objects.filter(pk=activity_id,user_id=c.user_id,date=c.date).exclude(source="demo").first()
    if not a:raise RouteError("owned activity on same date required")
    timer=a.duration_seconds
    actual_distance=a.distance_km if type(a.distance_km) in (int,float) and isfinite(a.distance_km) and a.distance_km>0 else None
    exact=type(timer) in (int,float) and isfinite(timer) and 0<timer<=86400
    minutes=round(timer/60,2) if exact else a.minutes
    s=current_scenario(c)
    expected=s["moving_minutes"] if s else None
    return {"activity_id":a.pk,"activity_title":a.title,"recorded_distance_km":actual_distance,
            "recorded_timer_minutes":minutes,"timer_source":"recorded_duration_seconds" if exact else "rounded_activity_minutes",
            "scenario_moving_minutes":expected,
            "difference_timer_vs_scenario_minutes":round(minutes-expected,2) if expected is not None else None,
            "scenario_distance_km":s["distance_km"] if s else None,
            "distance_difference_km":round(actual_distance-s["distance_km"],2) if s and actual_distance is not None else None,
            "owner_reported_correspondence":True,"elapsed_time_comparison":False,
            "same_course_verified":False,"physiological_effect_estimated":False,"automatic_training_decision":False}

def change(c,user,today,body):
    if not isinstance(body,dict) or body.get("confirm") is not True:
        raise RouteError("explicit confirmation required")
    action=body.get("action")
    if action=="review_result" and set(body)=={"action","confirm","activity_id"}:
        return {**content(c,today),"result":result(c,today,body["activity_id"])}
    # Parse bytes before acquiring a DB lock, never store original GPX or encoded data.
    route=None
    if action=="set_route" and set(body)=={"action","confirm","gpx_base64"}:route=route_from_body(body)
    elif action=="remove_route" and set(body)=={"action","confirm"}:pass
    elif action=="save_scenario" and set(body)=={"action","confirm","basis","inputs"}:pass
    elif action=="remove_scenario" and set(body)=={"action","confirm"}:pass
    else:raise RouteError("invalid action")
    with transaction.atomic():
        c=Competition.objects.select_for_update().get(pk=c.pk,user=user)
        if timezone.localdate()!=today:raise RouteError("date changed")
        if action in ("set_route","remove_route"):
            c.route_profile=route
            # Keep existing scenario auditable but mark stale by binding. It must
            # not be reused silently after any course change.
            c.save(update_fields=["route_profile"])
        elif action=="remove_scenario":
            c.race_scenario=None;c.save(update_fields=["race_scenario"])
        else:
            if c.date<=today:raise RouteError("only before competition date")
            basis=body["basis"]
            distance=c.distance_km if basis=="declared" else (c.route_profile or {}).get("horizontal_distance_km") if basis=="gpx" else None
            s=calculate(distance,body["inputs"],route=c.route_profile if basis=="gpx" else None)
            c.race_scenario={**s,"binding":binding(c),"basis":basis,"saved_date":str(today)}
            c.save(update_fields=["race_scenario"])
    return content(c,today)

def reviewed_event_hints(user,event):
    if event:
        rows={str(c.pk):c for c in Competition.objects.filter(user=user,pk__in=[r["id"] for r in event["races"]])}
        for race in event["races"]:
            c=rows.get(race["id"])
            if c:
                s=current_scenario(c)
                race["scenario_minutes_hint"]=s["calendar_minutes"] if s else None
    return event
