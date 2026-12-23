"""Club challenge API: only explicitly shared summaries, never raw FIT or health data."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import math
import unicodedata

from django.db import transaction
from django.db.models import Count, Q, Prefetch, F
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, parser_classes
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from .authentication import ExpiringTokenAuthentication
from .models import Activity, ClubChallenge, ChallengeParticipant, ChallengeActivity, MemberIdentity, ActivitySeries
from .challenge_windows import calculate, MAX_PLAIN

PAGE = 50
METRICS = {"distance": ("distance_km", 2000, "km"), "elevation": ("elevation_m", 30000, "m"),
           "minutes": ("minutes", 1440, "min"), "pedal_time":(None,None,"pedaladas"), "power_time":(None,None,"W")}
TIMED = {"pedal_time","power_time"}


class TimedScoreThrottle(UserRateThrottle):
    rate = "12/min"
    scope = "challenge_timed_score"


def permitted(request):
    return request.is_secure() and isinstance(request.auth, Token) and request.user.username.lower() != "demo"


def error(message, status=400):
    return Response({"detail":message}, status=status)


def offset(request):
    if set(request.query_params) - {"offset"}:
        raise ValueError()
    v = request.query_params.get("offset","0")
    if len(v)>5 or not v.isascii() or not v.isdigit() or int(v)>10000:
        raise ValueError()
    return int(v)


def clean_text(value, limit, required=False):
    if not isinstance(value,str) or len(value)>limit or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError()
    result=value.strip()
    if required and not result:
        raise ValueError()
    return result


def day(value):
    if not isinstance(value,str):
        raise ValueError()
    parsed=date.fromisoformat(value)
    if parsed.isoformat()!=value:
        raise ValueError()
    return parsed


def state(c,today):
    if c.cancelled:return "cancelled"
    if today<c.start:return "upcoming"
    if today<=c.end:return "active"
    if today<=c.end+timedelta(days=7):return "closing"
    return "closed"


def amount(c,a):
    if c.metric in TIMED:return None
    field, maximum, _ = METRICS[c.metric]
    value=getattr(a,field)
    if value is None or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<value<=maximum:
        return None
    return Decimal(str(value))


def valid_activity(c,a,owner_id,today):
    return (a.user_id==owner_id and a.source=="garmin" and bool(a.garmin_activity_id)
            and c.start<=a.date<=min(today,c.end) and (c.metric in TIMED or amount(c,a) is not None))


def display_value(c,d):
    return float(d.quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)) if c.metric in TIMED or c.metric=="distance" else int(d)


def summary(c,user,today,joined=False,count=None):
    if count is None:
        count=c.participants.filter(user__is_active=True).count()
    return {"id":c.pk,"title":c.title,"description":c.description,"start":str(c.start),"end":str(c.end),
            "metric":c.metric,"unit":METRICS[c.metric][2],"target":c.target,"duration_s":c.duration_s,"status":state(c,today),
            "joined":joined,"participant_count":count,"creator":c.creator_id==user.pk}


def details(c,user,today):
    # Outsiders get only the summary, without loading linked activities.
    if c.cancelled or not c.participants.filter(user=user).exists():
        return {**summary(c,user,today),"results":None,"own_shared":[]}
    links=ChallengeActivity.objects.select_related("activity").only("participant_id","activity_id","measured_value","source_digest",
        "activity__id","activity__user_id","activity__title","activity__date","activity__source","activity__garmin_activity_id",
        "activity__file_digest","activity__distance_km","activity__elevation_m","activity__minutes")
    participants=list(c.participants.filter(user__is_active=True).prefetch_related(Prefetch("shared",queryset=links)))
    me=next((p for p in participants if p.user_id==user.pk),None)
    result=summary(c,user,today,me is not None,len(participants))
    # Non-participants can see the challenge, not its results or participants' identities.
    result["results"]=None
    result["own_shared"]=[]
    if me is None or c.cancelled:return result
    nicknames=dict(MemberIdentity.objects.filter(user_id__in=[p.user_id for p in participants]).values_list("user_id","nickname"))
    rows=[]
    archive_digests=dict(ActivitySeries.objects.filter(activity_id__in=[
        link.activity_id for p in participants for link in p.shared.all()]).values_list("activity_id","source_digest")) if c.metric in TIMED else {}
    for p in participants:
        shared=[]
        for link in p.shared.all():
            a=link.activity
            if not valid_activity(c,a,p.user_id,today):continue
            val=amount(c,a)
            if c.metric in TIMED:
                if not a.file_digest or link.source_digest!=a.file_digest or archive_digests.get(a.pk)!=a.file_digest:continue
                val=link.measured_value
            if val is not None:shared.append((a,val))
        scores=[val for _,val in shared]
        total=(max(scores) if c.metric in TIMED else sum(scores,Decimal(0))) if scores else None
        rows.append({"alias":nicknames.get(p.user_id) or f"Socio {p.pk}", "me":p.pk==me.pk,
                     "count":len(shared),"value":display_value(c,total) if total is not None else None})
        if p.pk==me.pk:
            values={a.pk:val for a,val in shared}
            # Let the owner unlink even an invalidated archived result.
            result["own_shared"]=[{"id":link.activity_id,"title":link.activity.title,"date":str(link.activity.date),
                "value":display_value(c,values[link.activity_id]) if link.activity_id in values else None} for link in p.shared.all()
                if link.activity.user_id==p.user_id]
    rows.sort(key=lambda r:(r["value"] is None,-(r["value"] or 0),r["alias"].casefold()))
    prev=None
    rank=0
    for i,r in enumerate(rows,1):
        if r["value"] is None:r["rank"]=None
        else:
            if r["value"]!=prev:rank=i
            r["rank"]=rank
            prev=r["value"]
    result["results"]=rows
    return result


@api_view(["GET","POST"])
@authentication_classes([ExpiringTokenAuthentication])
@parser_classes([JSONParser])
def challenges(request):
    if not permitted(request):return error("Desafíos disponibles para socios por HTTPS.",403)
    today=timezone.localdate()
    if request.method=="GET":
        try: pos=offset(request)
        except ValueError:return error("Paginación inválida.")
        qs=ClubChallenge.objects.annotate(n=Count("participants",filter=Q(participants__user__is_active=True)))
        rows=list(qs[pos:pos+PAGE+1])
        joined=set(ChallengeParticipant.objects.filter(user=request.user,challenge_id__in=[c.pk for c in rows]).values_list("challenge_id",flat=True))
        return Response({"challenges":[summary(c,request.user,today,c.pk in joined,c.n) for c in rows[:PAGE]],
                         "next_offset":pos+PAGE if len(rows)>PAGE else None})
    if request.query_params:return error("Solicitud inválida.")
    body=request.data
    if not isinstance(body,dict) or set(body)!={"title","description","metric","target","start","end","duration_s"}:
        return error("Completa los campos del desafío.")
    try:
        title=clean_text(body["title"],80,True)
        description=clean_text(body["description"],500)
        start,end=day(body["start"]),day(body["end"])
        metric,target=body["metric"],body["target"]
        duration=body["duration_s"]
        if (not isinstance(metric,str) or metric not in METRICS or type(target) is not int or not 1<=target<=100000
                or (metric in TIMED and (type(duration) is not int or not 5<=duration<=3600))
                or (metric not in TIMED and duration is not None)
                or (metric=="power_time" and target>3000) or (metric=="pedal_time" and target>5*duration)
                or not today<=start<=today+timedelta(days=365) or not start<=end<=start+timedelta(days=89)):
            raise ValueError()
    except (ValueError,TypeError,OverflowError):
        return error("Revisa el objetivo y las fechas: inicio desde hoy, duración máxima de 90 días.")
    from django.contrib.auth import get_user_model
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if ClubChallenge.objects.filter(creator=request.user,cancelled=False,end__gte=today).count()>=5:
            return error("Máximo cinco desafíos propios activos o futuros.",409)
        c=ClubChallenge.objects.create(creator=request.user,title=title,description=description,
                                      start=start,end=end,metric=metric,target=target,duration_s=duration)
    return Response(details(c,request.user,today),status=201)


@api_view(["GET","POST"])
@authentication_classes([ExpiringTokenAuthentication])
@parser_classes([JSONParser])
def challenge(request,pk):
    if not permitted(request):return error("Desafíos disponibles para socios por HTTPS.",403)
    if request.query_params:return error("Solicitud inválida.")
    today=timezone.localdate()
    if request.method=="GET":
        c=ClubChallenge.objects.filter(pk=pk).first()
        return Response(details(c,request.user,today)) if c else error("Desafío no encontrado.",404)
    body=request.data
    if not isinstance(body,dict):return error("Solicitud inválida.")
    action=body.get("action")
    if not isinstance(action,str):return error("Solicitud inválida.")
    with transaction.atomic():
        c=ClubChallenge.objects.select_for_update().filter(pk=pk).first()
        if c is None:return error("Desafío no encontrado.",404)
        p=ChallengeParticipant.objects.filter(challenge=c,user=request.user).first()
        if action in ("join","leave","cancel") and set(body)=={"action","confirm"} and body["confirm"] is True:
            if action=="join":
                if state(c,today) not in ("active","upcoming"):return error("Inscripción cerrada.",409)
                ChallengeParticipant.objects.get_or_create(challenge=c,user=request.user)
            elif action=="leave":
                if p:p.delete() # withdraw all shared activity links, keep actual activities
            else:
                if c.creator_id!=request.user.pk:return error("Solo quien creó el desafío puede cancelarlo.",403)
                c.cancelled=True
                c.save(update_fields=["cancelled"])
                c.participants.all().delete()
        elif action in ("link","unlink","preview") and set(body)=={"action","activity_id","confirm"} and body["confirm"] is True and type(body["activity_id"]) is int and 0<body["activity_id"]<2**63:
            if p is None:return error("Acepta primero el desafío.",403)
            if action=="unlink":
                ChallengeActivity.objects.filter(participant=p,activity_id=body["activity_id"]).delete()
            else:
                if state(c,today) not in ("active","closing"):return error("Plazo de registros cerrado.",409)
                a=Activity.objects.filter(pk=body["activity_id"],user=request.user).first()
                if not a or not valid_activity(c,a,request.user.pk,today):return error("Actividad Garmin no elegible.",400)
                value=None
                if c.metric in TIMED:
                    if not TimedScoreThrottle().allow_request(request,None):return error("Espera antes de calcular otro intervalo.",429)
                    value=calculate(a,c.metric,c.duration_s)
                    if value is None:return error("No hay intervalo continuo válido en el FIT archivado.",409)
                if action=="preview":
                    return Response({"value":display_value(c,value if c.metric in TIMED else amount(c,a)),"unit":METRICS[c.metric][2]})
                ChallengeActivity.objects.get_or_create(participant=p,activity=a,defaults={
                    "measured_value":value,"source_digest":a.file_digest if c.metric in TIMED else ""})
        else:return error("Solicitud inválida.")
    return Response(details(c,request.user,today))


@api_view(["GET"])
@authentication_classes([ExpiringTokenAuthentication])
def eligible(request,pk):
    if not permitted(request):return error("Desafíos disponibles para socios por HTTPS.",403)
    try:pos=offset(request)
    except ValueError:return error("Paginación inválida.")
    c=ClubChallenge.objects.filter(pk=pk).first()
    if not c:return error("Desafío no encontrado.",404)
    p=ChallengeParticipant.objects.filter(challenge=c,user=request.user).first()
    if not p:return error("Acepta primero el desafío.",403)
    today=timezone.localdate()
    if state(c,today) not in ("active","closing"):return Response({"activities":[],"next_offset":None})
    qs=Activity.objects.filter(user=request.user,source="garmin",date__range=(c.start,min(today,c.end))).exclude(garmin_activity_id__isnull=True).exclude(garmin_activity_id="")
    if c.metric in TIMED:
        qs=qs.filter(observed_series__plain_bytes__lte=MAX_PLAIN,observed_series__source_digest=F("file_digest"))
    else:
        field,maximum,_=METRICS[c.metric]
        qs=qs.filter(**{field+"__gt":0,field+"__lte":maximum})
    qs=qs.exclude(pk__in=p.shared.values_list("activity_id",flat=True)).defer("power_summary","heart_rate_summary")
    rows=list(qs[pos:pos+PAGE+1])
    return Response({"activities":[{"id":a.pk,"title":a.title,"date":str(a.date),"value":None if c.metric in TIMED else display_value(c,amount(c,a))}
                                   for a in rows[:PAGE] if valid_activity(c,a,request.user.pk,today)],
                     "next_offset":pos+PAGE if len(rows)>PAGE else None})
