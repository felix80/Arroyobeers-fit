"""User-specified arithmetic scenarios, not performance or nutrition prescriptions."""
from math import ceil,isfinite
from .route import RouteError

def number(v,lo,hi):
    if type(v) not in (int,float) or not isfinite(v) or not lo<=v<=hi:
        raise RouteError("invalid numeric scenario")
    return v

def whole(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise RouteError("invalid count")
    return v

def calculate(distance_km,body,*,route=None):
    if not isinstance(body,dict) or set(body) not in (
       {"speed_kmh","stop_minutes","food_items","start_bottles","refill_stops"},
       {"speed_kmh","stop_minutes","food_items","start_bottles","refill_stops","terrain_speeds"}):
        raise RouteError("invalid scenario fields")
    distance_km=number(distance_km,.1,2000)
    speed=number(body["speed_kmh"],1,100)
    stop=whole(body["stop_minutes"],0,1440)
    items=None if body["food_items"] is None else whole(body["food_items"],0,200)
    bottles=None if body["start_bottles"] is None else whole(body["start_bottles"],0,20)
    refills=None if body["refill_stops"] is None else whole(body["refill_stops"],0,100)
    terrain=body.get("terrain_speeds")
    components=None
    moving=distance_km/speed*60
    if terrain is not None:
        if (route is None or not isinstance(terrain,dict) or set(terrain)!={"up","level","down"}
                or route.get("grade_assessed_m",0)<=0):
            raise RouteError("terrain assumptions require GPX grade windows")
        speeds={k:number(v,1,100) for k,v in terrain.items()}
        g=route["grade_distance_m"]
        distances={"up":g["up"]+g["steep_up"],"level":g["level"],"down":g["down"]+g["steep_down"]}
        residual=number(route["horizontal_distance_m"],1,2_000_000)-sum(distances.values())
        if residual<-.001:raise RouteError("inconsistent route distance")
        distances["unknown"]=max(0,residual)
        speeds["unknown"]=speed
        components={k:{"distance_km":round(m/1000,3),"assumed_speed_kmh":speeds[k],
                        "moving_minutes":round(m/1000/speeds[k]*60,2)} for k,m in distances.items()}
        moving=sum(m/1000/speeds[k]*60 for k,m in distances.items())
    total=ceil(moving+stop)
    if total>1440:raise RouteError("scenario exceeds planning day")
    return {"distance_km":distance_km,"speed_kmh":speed,"stop_minutes":stop,
            "moving_minutes":round(moving,2),"calendar_minutes":total,"terrain_speeds":terrain,
            "terrain_components":components,
            "logistics":{"food_items":items,"start_bottles":bottles,"refill_stops":refills},
            "time_kind":"user_terrain_speed_arithmetic" if terrain is not None else "user_speed_arithmetic",
            "physiological_prediction":False,"fueling_prescribed":False,"automatic_training_decision":False}
