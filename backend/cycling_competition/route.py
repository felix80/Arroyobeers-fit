"""Bounded GPX track geometry. No coordinates or raw data leave the parser."""
from bisect import bisect_right
from hashlib import sha256
from math import asin, cos, isfinite, radians, sin, sqrt
from xml.etree import ElementTree as ET

MAX_BYTES=2_000_000
MAX_POINTS=25_000
MAX_SEGMENTS=128
EARTH_M=6_371_008.8
GRADE_WINDOW_M=100.0
MAX_INTERPOLATION_LEG_M=200.0
MAX_DISTANCE_M=2_000_000
BANDS=("steep_down","down","level","up","steep_up")

class RouteError(ValueError):
    pass

def finite(s,low,high):
    try:v=float(s)
    except (ValueError,TypeError):raise RouteError("invalid numeric field") from None
    if not isfinite(v) or not low<=v<=high:raise RouteError("out of range")
    return v

def distance(a,b):
    lat1,lon1,lat2,lon2=map(radians,(a[0],a[1],b[0],b[1]))
    q=sin((lat2-lat1)/2)**2+cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return 2*EARTH_M*asin(sqrt(min(1,max(0,q))))

def parse_gpx(raw):
    """Single track, multiple disconnected segments. UTF-8 only; no DTD/entities."""
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_BYTES:raise RouteError("GPX size")
    try:s=raw.decode("utf-8-sig")
    except UnicodeDecodeError:raise RouteError("UTF-8 GPX required") from None
    if "\x00" in s or "<!DOCTYPE" in s.upper() or "<!ENTITY" in s.upper():raise RouteError("DTD or invalid XML")
    # Parse decoded text; a conflicting XML encoding declaration must not reinterpret bytes.
    try:root=ET.fromstring(s)
    except (ET.ParseError,ValueError,LookupError):raise RouteError("invalid XML") from None
    if root.tag not in ("gpx","{http://www.topografix.com/GPX/1/1}gpx","{http://www.topografix.com/GPX/1/0}gpx"):
        raise RouteError("GPX root required")
    if sum(1 for _ in root.iter())>150_000:raise RouteError("XML element limit")
    ns=root.tag[:-3]
    tracks=root.findall(ns+"trk")
    if len(tracks)!=1 or root.findall(ns+"rte"):raise RouteError("exactly one GPX track required")
    segments=[];n=0
    for seg in tracks[0].findall(ns+"trkseg"):
        points=[]
        for pt in seg.findall(ns+"trkpt"):
            n+=1
            if n>MAX_POINTS:raise RouteError("point limit")
            lat,lon=finite(pt.get("lat"),-90,90),finite(pt.get("lon"),-180,180)
            elevations=pt.findall(ns+"ele")
            if len(elevations)>1:raise RouteError("ambiguous elevation")
            h=finite(elevations[0].text,-500,9000) if elevations else None
            points.append((lat,lon,h))
        if len(points)<2:raise RouteError("short segment")
        segments.append(points)
        if len(segments)>MAX_SEGMENTS:raise RouteError("segment limit")
    if not segments:raise RouteError("no track segments")
    return segments

def band(g):
    return "steep_down" if g < -8 else "down" if g < -3 else "level" if g < 3 else "up" if g < 8 else "steep_up"

def segment_geometry(points):
    """All positive horizontal legs; duplicate points with inconsistent altitude
    break reviewable windows on both adjacent legs instead of silently choosing a height."""
    ds=[0.0];hs=[points[0][2]];large=duplicate=missing=0
    for p,q in zip(points,points[1:]):
        m=distance(p,q)
        if m < .001:
            duplicate+=1
            if hs[-1]!=q[2]:hs[-1]=None
            continue
        large+=m>MAX_INTERPOLATION_LEG_M
        ds.append(ds[-1]+m);hs.append(q[2])
    if len(ds)<2:raise RouteError("zero-length segment")
    valid=[hs[i] is not None and hs[i+1] is not None and ds[i+1]-ds[i]<=MAX_INTERPOLATION_LEG_M for i in range(len(ds)-1)]
    missing=sum(hs[i] is None or hs[i+1] is None for i in range(len(ds)-1))
    prefix=[0]
    for v in valid:prefix.append(prefix[-1]+(not v))
    return ds,hs,prefix,large,duplicate,missing

def interpolate(ds,hs,prefix,a,b):
    """Linear endpoints only if every intersected leg is short and has usable elevations."""
    left=max(0,min(len(ds)-2,bisect_right(ds,a)-1))
    # End at a knot belongs to the preceding leg, avoiding need for future data.
    from bisect import bisect_left
    right=max(0,min(len(ds)-2,bisect_left(ds,b)-1))
    if prefix[right+1]!=prefix[left]:return None
    def h(i,p):return hs[i]+(hs[i+1]-hs[i])*(p-ds[i])/(ds[i+1]-ds[i])
    return h(left,a),h(right,b)

def describe(raw):
    geoms=[segment_geometry(p) for p in parse_gpx(raw)]
    total=sum(g[0][-1] for g in geoms)
    if not 0<total<=MAX_DISTANCE_M:raise RouteError("track distance limit")
    grade={k:0.0 for k in BANDS};assessed=0.0;gain=loss=0.0
    raw_gain=raw_loss=0.0;missing=large=duplicate=0
    sections=[];profiles=[];offset=0.0
    # Max ~256 sampled profile points plus segment endpoints. No exact GPS coordinates.
    plot_step=max(100.0,total/240)
    for index,(ds,hs,prefix,lg,dup,mis) in enumerate(geoms,1):
        length=ds[-1];large+=lg;duplicate+=dup;missing+=mis
        for a,b in zip(hs,hs[1:]):
            if a is not None and b is not None:raw_gain+=max(0,b-a);raw_loss+=max(0,a-b)
        # 5 km sections per segment; remaining short section explicit.
        sec=[]
        for j in range(0,int(length//5000)+1):
            start=j*5000;end=min(length,start+5000)
            if end-start<.05:continue
            sec.append({"segment":index,"start_km":round((offset+start)/1000,3),
                        "end_km":round((offset+end)/1000,3),"distance_m":end-start,
                        "assessed_m":0.0,"up_m":0.0,"down_m":0.0,"steep_up_m":0.0,
                        "grade_distance_m":{k:0.0 for k in BANDS}})
        # The 100 m windows are independent and aligned with section boundaries.
        for i in range(int(length//GRADE_WINDOW_M)):
            a=i*GRADE_WINDOW_M;b=a+GRADE_WINDOW_M
            pair=interpolate(ds,hs,prefix,a,b)
            if pair is None:continue
            dh=pair[1]-pair[0];key=band(100*dh/GRADE_WINDOW_M)
            grade[key]+=GRADE_WINDOW_M;assessed+=GRADE_WINDOW_M
            gain+=max(0,dh);loss+=max(0,-dh)
            box=sec[int(a//5000)]
            box["assessed_m"]+=GRADE_WINDOW_M;box["up_m"]+=max(0,dh);box["down_m"]+=max(0,-dh)
            box["grade_distance_m"][key]+=GRADE_WINDOW_M
            if key=="steep_up":box["steep_up_m"]+=GRADE_WINDOW_M
        for b in sec:
            for k in ("distance_m","assessed_m","up_m","down_m","steep_up_m"):b[k]=round(b[k],1)
        sections.extend(sec)
        # For plotting split at unqualified sample spans. Single elevations alone
        # are not a line. Each original segment starts an independent polyline.
        points=[];runs=[];a=0.0
        while a<length:
            b=min(length,a+plot_step)
            pair=interpolate(ds,hs,prefix,a,b)
            if pair is None:
                if len(points)>=2:runs.append(points)
                points=[]
            else:
                if not points:points.append([round((offset+a)/1000,4),round(pair[0],1)])
                points.append([round((offset+b)/1000,4),round(pair[1],1)])
            a=b
        if len(points)>=2:runs.append(points)
        profiles.extend(runs);offset+=length
    return {"version":1,"digest":sha256(raw).hexdigest(),
            "horizontal_distance_km":round(total/1000,3),"horizontal_distance_m":round(total,3),"segments":len(geoms),
            "raw_elevation_gain_m":round(raw_gain,1) if not missing else None,
            "raw_elevation_loss_m":round(raw_loss,1) if not missing else None,
            "reviewed_window_gain_m":round(gain,1),"reviewed_window_loss_m":round(loss,1),
            "grade_window_m":int(GRADE_WINDOW_M),"max_interpolation_leg_m":int(MAX_INTERPOLATION_LEG_M),
            "grade_distance_m":grade,"grade_assessed_m":assessed,"grade_unknown_m":round(max(0,total-assessed),1),
            "grade_coverage_pct":round(100*assessed/total,1),
            "sections":sections,"profile_runs":profiles,
            "elevation_missing_legs":missing,"sparse_legs":large,"duplicate_location_legs":duplicate,
            "raw_elevation_not_corrected":True,"segment_gaps_bridged":False,
            "coordinates_returned":False,"estimated_time":None,"automatic_training_decision":False}
