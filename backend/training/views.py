import re
from django.utils import timezone
from django.shortcuts import render
from rest_framework import viewsets, status
from rest_framework.decorators import api_view, action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from django.db import IntegrityError, transaction
from .fit_import import decode_activity, FitImportError, MAX_FIT_BYTES
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.authtoken.models import Token
from rest_framework.throttling import ScopedRateThrottle
from .models import Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord,Competition
from .serializers import ProfileSerializer,ActivitySerializer,WorkoutSerializer,EventSerializer,ReferenceSerializer,FTPRecordSerializer,HRThresholdSerializer,CompetitionSerializer
from .metrics import summarize, performance
from .heart_rate import user_hr_metrics
from .workout_fit import encode_workout
from django.http import HttpResponse
from .coach import build_context, build_prompt, TASKS, parse_plan, inspect_plan, accept_plan

class Login(ObtainAuthToken):
    throttle_classes=[ScopedRateThrottle]
    throttle_scope="login"

@api_view(["POST"])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=204)

@api_view(["GET","PATCH"])
def profile(request):
    obj,_=Profile.objects.get_or_create(user=request.user)
    serializer=ProfileSerializer(obj,data=request.data,partial=True) if request.method=="PATCH" else ProfileSerializer(obj)
    if request.method=="PATCH":
        serializer.is_valid(raise_exception=True)
        serializer.save()
    return Response(serializer.data)

@api_view(["GET"])
def dashboard(request):
    p,_=Profile.objects.get_or_create(user=request.user)
    today=timezone.localdate()
    return Response({"username":request.user.username,"profile":ProfileSerializer(p).data,"week":summarize(Activity.objects.filter(user=request.user,date__gte=today-timezone.timedelta(days=6),date__lte=today),today),"next_workout":WorkoutSerializer(Workout.objects.filter(user=request.user,date__gte=today,completed=False).first()).data if Workout.objects.filter(user=request.user,date__gte=today,completed=False).exists() else None,"integrations":{"garmin":"personal_imported" if Activity.objects.filter(user=request.user,source="garmin").exists() else "pending","chatgpt":"manual_export"}})

class OwnedViewSet(viewsets.ModelViewSet):
    def get_queryset(self): return self.serializer_class.Meta.model.objects.filter(user=self.request.user)
    def perform_create(self,serializer): serializer.save(user=self.request.user)

class Competitions(OwnedViewSet):
    serializer_class=CompetitionSerializer

class Activities(OwnedViewSet):
    serializer_class=ActivitySerializer

    @action(detail=False,methods=["post"],url_path="import-fit",parser_classes=[MultiPartParser])
    def import_fit(self,request):
        uploaded=request.FILES.get("file")
        if not uploaded or uploaded.size>MAX_FIT_BYTES or not uploaded.name.lower().endswith(".fit"):
            return Response({"detail":"Selecciona un archivo .fit de hasta 10 MB."},status=400)
        ftp=request.data.get("ftp_at_activity")
        if ftp not in (None,""):
            try:
                ftp=int(ftp)
                if not 40<=ftp<=700:
                    raise ValueError()
            except (TypeError,ValueError):
                return Response({"detail":"FTP histórico inválido (40–700 W)."},status=400)
        else:
            ftp=None
        try:
            values=decode_activity(uploaded.read(MAX_FIT_BYTES+1))
        except FitImportError as exc:
            return Response({"detail":str(exc)},status=400)
        values["ftp_at_activity"]=ftp
        try:
            with transaction.atomic():
                obj,created=Activity.objects.get_or_create(user=request.user,file_digest=values.pop("file_digest"),defaults=values)
        except IntegrityError:
            return Response({"detail":"No se pudo guardar la actividad; repite la solicitud."},status=409)
        return Response({"created":created,"activity":self.get_serializer(obj).data},status=201 if created else 200)

class Workouts(OwnedViewSet):
    serializer_class=WorkoutSerializer

    @action(detail=True,methods=["get"],url_path="fit")
    def fit(self,request,pk=None):
        data,name=encode_workout(self.get_object())
        response=HttpResponse(data,content_type="application/vnd.ant.fit")
        response["Content-Disposition"]=f'attachment; filename="{name}"'
        response["Cache-Control"]="private, no-store"
        return response

class Events(viewsets.ReadOnlyModelViewSet):
    queryset=Event.objects.all()
    serializer_class=EventSerializer
    @action(detail=True,methods=["post"])
    def attendance(self,request,pk=None):
        e=self.get_object()
        joined=request.data.get("joined")
        if type(joined) is not bool: return Response({"detail":"joined debe ser booleano"},status=400)
        if joined: e.participants.add(request.user)
        else: e.participants.remove(request.user)
        return Response(self.get_serializer(e).data)

class References(viewsets.ReadOnlyModelViewSet):
    queryset=Reference.objects.filter(reviewed=True)
    serializer_class=ReferenceSerializer

@api_view(["POST"])
def coach_context(request):
    question=request.data.get("question","")
    if not isinstance(question,str) or not question.strip() or len(question)>2000:
        return Response({"detail":"Pregunta obligatoria de hasta 2000 caracteres"},status=400)
    task=request.data.get("task","question")
    feedback=request.data.get("feedback","")
    if not isinstance(task,str) or task not in TASKS or not isinstance(feedback,str) or len(feedback)>1000:
        return Response({"detail":"Tipo de consulta o anotaciones inválidos."},status=400)
    context=build_context(request.user,question.strip(),task,feedback.strip())
    # Reviewed club entries are optional additional references. Limit size and avoid exposing unpublished drafts.
    words=set(re.findall(r"\w{4,}",question.lower()))
    refs=sorted(Reference.objects.filter(reviewed=True),key=lambda r: len(words & set(re.findall(r"\w{4,}",(r.title+" "+r.tags+" "+r.summary).lower()))),reverse=True)[:3]
    context["references"]=[{"title":r.title,"url":r.url,"summary":r.summary[:1500]} for r in refs]
    return Response({"mode":"context_only","prompt":build_prompt(context),"context":context})

@api_view(["POST"])
def coach_plan(request):
    if not isinstance(request.data,dict) or set(request.data)!={"plan","confirm"} or type(request.data["confirm"]) is not bool:
        return Response({"detail":"Indica plan y confirmación booleana."},status=400)
    sessions=parse_plan(request.data["plan"])
    if request.data["confirm"]:
        return Response(accept_plan(request.user,sessions))
    rows=inspect_plan(request.user,sessions)
    return Response({"sessions":rows,"minutes":sum(r["minutes"] for r in rows),"has_conflicts":any(r["status"]=="conflict" for r in rows)})

def home(request): return render(request,"training/index.html")

@api_view(["GET", "POST"])
def ftp_history(request):
    if request.method=="POST":
        serializer=FTPRecordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        FTPRecord.objects.update_or_create(user=request.user,date=serializer.validated_data["date"],defaults={"watts":serializer.validated_data["watts"]})
    return Response(FTPRecordSerializer(FTPRecord.objects.filter(user=request.user),many=True).data)

@api_view(["GET"])
def performance_dashboard(request):
    try:
        days=int(request.query_params.get("days",30))
        if days not in (30,90):
            raise ValueError()
    except (ValueError,TypeError):
        return Response({"detail":"Intervalo válido: 30 o 90 días."},status=400)
    today=timezone.localdate()
    # Limit history on low-memory hardware; one year is the import pilot maximum.
    activities=Activity.objects.filter(user=request.user,date__range=(today-timezone.timedelta(days=364),today)).order_by("date","id")
    history=FTPRecord.objects.filter(user=request.user,date__lte=today)
    activities=list(activities)
    result=performance(activities,history,today,days)
    result["heart_rate"]=user_hr_metrics(request.user,activities,today,days)
    start=today-timezone.timedelta(days=days-1)
    planned=Workout.objects.filter(user=request.user,date__range=(start,today))
    result["plan_comparison"]={"planned_minutes":sum(w.minutes for w in planned),
                               "planned_sessions":len(planned),"confirmed_completed":sum(w.completed for w in planned),
                               "recorded_minutes":result["summary"]["minutes"],"recorded_sessions":result["summary"]["activities"],
                               "notice":"Comparación de volumen por periodo; no implica que una actividad corresponda a una sesión planificada."}
    end=today+timezone.timedelta(days=90)
    result["calendar"]=sorted([
        *[{"date":w.date.isoformat(),"title":w.title,"kind":"workout","completed":w.completed} for w in Workout.objects.filter(user=request.user,date__range=(today,end))],
        *[{"date":e.date.isoformat(),"title":e.title,"kind":"event"} for e in Event.objects.filter(participants=request.user,date__range=(today,end))],
        *[{"date":e.date.isoformat(),"title":e.title,"kind":"competition"} for e in Competition.objects.filter(user=request.user,date__range=(today,end))],
    ],key=lambda x:x["date"])
    return Response(result)

@api_view(["GET","POST"])
def hr_thresholds(request):
    if request.method=="POST":
        serializer=HRThresholdSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data=serializer.validated_data
        HRThresholdRecord.objects.update_or_create(user=request.user,date=data["date"],defaults={"vt1_bpm":data["vt1_bpm"],"vt2_bpm":data["vt2_bpm"]})
    return Response(HRThresholdSerializer(HRThresholdRecord.objects.filter(user=request.user),many=True).data)
