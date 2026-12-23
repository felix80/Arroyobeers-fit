import re
from datetime import date
from django.utils import timezone
from django.shortcuts import render
from rest_framework import viewsets, status
from rest_framework.decorators import api_view, action, permission_classes, authentication_classes, throttle_classes
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from django.db import IntegrityError, transaction
from .fit_import import decode_activity, FitImportError, MAX_FIT_BYTES
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.authtoken.models import Token
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.permissions import AllowAny
from .authentication import expired
from .models import Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord,Competition,SeasonBlock,CoachNote,Wellbeing,MemberIdentity
from .serializers import ProfileSerializer,ActivitySerializer,WorkoutSerializer,EventSerializer,ReferenceSerializer,FTPRecordSerializer,HRThresholdSerializer,CompetitionSerializer,SeasonBlockSerializer,CoachNoteSerializer
from .metrics import performance
from .analytics import advanced_analytics, recent_overview, observed_records
from .focus import training_focus
from .wellbeing import FIELDS as WELLBEING_FIELDS, wellbeing_rows, coach_wellbeing
from .workout_fit import encode_workout
from django.http import HttpResponse
from .coach import build_context, build_prompt, TASKS, parse_plan, inspect_plan, accept_plan

class Login(ObtainAuthToken):
    authentication_classes=[]
    throttle_classes=[ScopedRateThrottle]
    throttle_scope="login"

    def post(self, request, *args, **kwargs):
        serializer=self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user=serializer.validated_data["user"]
        with transaction.atomic():
            locked=get_user_model().objects.select_for_update().get(pk=user.pk)
            if not locked.is_active or locked.password != user.password:
                return Response({"detail":"Las credenciales han cambiado; vuelve a iniciar sesión."}, status=400)
            token,_=Token.objects.get_or_create(user=locked)
            if expired(token):
                token.delete()
                token=Token.objects.create(user=user)
        return Response({"token":token.key})

@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    return Response({"status":"ok"})

@api_view(["POST"])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=204)

class PasswordChangeThrottle(UserRateThrottle):
    scope = "password_change"


@api_view(["POST"])
@throttle_classes([PasswordChangeThrottle])
def change_password(request):
    body = request.data
    if (not isinstance(body, dict) or set(body) != {"current_password", "new_password"}
            or any(not isinstance(v, str) or not 1 <= len(v) <= 256 for v in body.values())):
        return Response({"detail": "Introduce la contraseña actual y la nueva (máximo 256 caracteres)."}, status=400)
    with transaction.atomic():
        user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if not user.is_active or not user.check_password(body["current_password"]):
            return Response({"detail": "La contraseña actual no es correcta."}, status=400)
        if body["current_password"] == body["new_password"]:
            return Response({"detail": "La nueva contraseña debe ser diferente."}, status=400)
        try:
            validate_password(body["new_password"], user)
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=400)
        user.set_password(body["new_password"])
        user.save(update_fields=["password"])
        Token.objects.filter(user=user).delete()
    return Response(status=204)


@api_view(["GET","POST"])
def garmin_history(request):
    from django.conf import settings
    if settings.GARMIN_INDIVIDUAL_ENABLED:
        from .garmin_individual_api import history_response
        return history_response(request)
    from .garmin_personal import load_config, GarminError
    from .garmin_queue import GarminQueue
    if settings.DEBUG or request.user.is_superuser or request.user.username=="demo":
        return Response({"status":"unavailable","message":"La sincronización personal no está disponible para esta cuenta."})
    try:
        cfg=load_config()
        if cfg["username"]!=request.user.username:
            return Response({"status":"unavailable","message":"No hay una cuenta Garmin personal configurada para tu usuario."})
        queue=GarminQueue()
        if request.method=="POST":
            if request.data:
                return Response({"detail":"No se requieren credenciales ni parámetros."},status=400)
            return Response(queue.enqueue(request.user.pk),status=202)
        return Response(queue.status(request.user.pk))
    except (GarminError,OSError,ValueError,TypeError):
        return Response({"status":"unavailable","message":"La sincronización Garmin no está disponible. Consulta al administrador."})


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
    activities=list(Activity.objects.filter(user=request.user,date__range=(today-timezone.timedelta(days=13),today)).defer("power_summary"))
    ftp=list(FTPRecord.objects.filter(user=request.user,date__lte=today))
    hr=list(HRThresholdRecord.objects.filter(user=request.user,date__lte=today))
    overview=recent_overview(activities,ftp,hr,today)
    next_workout=Workout.objects.filter(user=request.user,date__gte=today,completed=False).first()
    records=wellbeing_rows(request.user,today,28)
    return Response({
        "username":request.user.username,"nickname":MemberIdentity.objects.filter(user=request.user).values_list("nickname",flat=True).first() or "", "profile":ProfileSerializer(p).data,
        "week":{**overview["current"],"period_days":7},"overview":overview,
        "wellbeing":{"today":str(today),"records":records},
        "training_focus":training_focus(request.user,p,today,include_titles=True),
        "next_workout":WorkoutSerializer(next_workout).data if next_workout else None,
        "integrations":{"garmin":"personal_imported" if Activity.objects.filter(user=request.user,source="garmin").exists() else "pending"},
    })


@api_view(["GET","POST","DELETE"])
def wellbeing(request):
    today=timezone.localdate()
    if request.method=="POST":
        body=request.data
        if not isinstance(body,dict) or set(body)!={"date",*WELLBEING_FIELDS} or body["date"]!=today.isoformat():
            return Response({"detail":"Solo se puede registrar el día actual del servidor. Actualiza la pantalla."},status=400)
        values={key:body[key] for key in WELLBEING_FIELDS}
        if not any(v is not None for v in values.values()) or any(v is not None and (type(v) is not int or not 1<=v<=5) for v in values.values()):
            return Response({"detail":"Indica al menos una valoración entre 1 y 5, o deja sin contestar."},status=400)
        Wellbeing.objects.update_or_create(user=request.user,date=today,defaults=values)
    elif request.method=="DELETE":
        # Explicit all-history deletion, or one exact date, always within the account.
        key=request.query_params.get("date","")
        rows=Wellbeing.objects.filter(user=request.user)
        if key=="all":
            rows.delete()
        else:
            try:
                day=date.fromisoformat(key)
                if day.isoformat()!=key:
                    raise ValueError()
            except ValueError:
                return Response({"detail":"Fecha incorrecta."},status=400)
            rows.filter(date=day).delete()
    return Response({"today":str(today),"records":wellbeing_rows(request.user,today,28)})

class OwnedViewSet(viewsets.ModelViewSet):
    def get_queryset(self): return self.serializer_class.Meta.model.objects.filter(user=self.request.user)
    def perform_create(self,serializer): serializer.save(user=self.request.user)

class CoachNotes(OwnedViewSet):
    serializer_class=CoachNoteSerializer

class SeasonBlocks(OwnedViewSet):
    serializer_class=SeasonBlockSerializer

class Competitions(OwnedViewSet):
    serializer_class=CompetitionSerializer

    @action(detail=True,methods=["get","post"],url_path="preparation")
    def preparation(self,request,pk=None):
        from cycling_competition.route import RouteError
        from .competition_preparation import content,change,route_cues
        c=self.get_object()
        try:
            data=(content(c,timezone.localdate()) if request.method=="GET"
                  else change(c,request.user,timezone.localdate(),request.data))
            data["route_cues"]=route_cues(data["route"])
            return Response(data,headers={"Cache-Control":"no-store"})
        except Competition.DoesNotExist:
            return Response({"detail":"Competición no disponible."},status=404)
        except (RouteError,ValueError,TypeError,OverflowError):
            return Response({"detail":"Revisa el GPX (un único track UTF-8 de hasta 2 MB), la fecha y los datos del escenario o resultado."},status=400)


class Activities(OwnedViewSet):
    serializer_class=ActivitySerializer

    def get_queryset(self):
        rows=super().get_queryset()
        # Summaries can be large; neither activity list serializes them.
        return rows.defer("power_summary","heart_rate_summary") if self.action=="list" else rows

    def get_serializer_context(self):
        context=super().get_serializer_context()
        if self.action=="list":
            # Account-scoped ordered history exactly matches effective_ftp's
            # date lookup, including missing and explicit per-activity values.
            context["ftp_history"]=list(FTPRecord.objects.filter(user=self.request.user).order_by("date"))
        return context

    def list(self,request,*args,**kwargs):
        # New Android client reads bounded pages; old API consumers retain their list contract.
        if "offset" not in request.query_params:
            return super().list(request,*args,**kwargs)
        try:
            offset=int(request.query_params["offset"])
            if not 0<=offset<=100000:
                raise ValueError()
        except (TypeError,ValueError):
            return Response({"detail":"Desplazamiento inválido."},status=400)
        rows=list(self.get_queryset().defer("power_summary","heart_rate_summary")[offset:offset+51])
        return Response({"activities":self.get_serializer(rows[:50],many=True).data,
                         "next_offset":offset+50 if len(rows)>50 else None})

    @action(detail=True,methods=["get","post"],url_path="sensor-review")
    def sensor_review(self,request,pk=None):
        from .garmin_review import evidence,confirm
        activity=self.get_object()
        if activity.source!="garmin" or request.user.username.lower()=="demo" or not request.is_secure():
            return Response({"status":"unavailable"},status=409)
        try:
            data=evidence(activity)[0] if request.method=="GET" else confirm(activity,request.data)
            return Response(data,headers={"Cache-Control":"private, no-store"})
        except (ValueError,OSError,KeyError,TypeError):
            return Response({"status":"review_unavailable"},status=409)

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

    @transaction.atomic
    def create(self,request,*args,**kwargs):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        return super().create(request,*args,**kwargs)

    @transaction.atomic
    def update(self,request,*args,**kwargs):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        return super().update(request,*args,**kwargs)

    @transaction.atomic
    def destroy(self,request,*args,**kwargs):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        return super().destroy(request,*args,**kwargs)

    def get_queryset(self):
        return super().get_queryset().select_related("linked_activity").defer("linked_activity__power_summary","linked_activity__heart_rate_summary")

    @action(detail=True,methods=["get"],url_path="link-candidates")
    def link_candidates(self,request,pk=None):
        workout=self.get_object()
        # A same-day summary is only a possible match, not interval compliance.
        from django.db.models import Q
        rows=Activity.objects.filter(user=request.user,date=workout.date,date__lte=timezone.localdate()).exclude(source="demo")
        rows=rows.filter(Q(planned_workout__isnull=True)|Q(planned_workout=workout))
        rows=list(rows.order_by("id").only("id","title","date","minutes","source")[:51])
        return Response({"activities":[{"id":a.id,"title":a.title,"minutes":a.minutes,"source":a.source,
            "difference_minutes":abs(a.minutes-workout.minutes),"linked":a.pk==workout.linked_activity_id}
            for a in sorted(rows[:50],key=lambda a:(abs(a.minutes-workout.minutes),a.pk))],
            "truncated":len(rows)>50,"automatic_link":False},headers={"Cache-Control":"private, no-store"})

    @action(detail=True,methods=["post"],url_path="link-activity")
    def link_activity(self,request,pk=None):
        workout=self.get_object()
        if not isinstance(request.data,dict) or set(request.data)!={"activity_id"}:
            return Response({"detail":"Indica activity_id o null para desvincular."},status=400)
        key=request.data["activity_id"]
        if key is not None and (type(key) is not int or key<=0):
            return Response({"detail":"Identificador inválido."},status=400)
        try:
            with transaction.atomic():
                workout=Workout.objects.select_for_update().get(pk=workout.pk,user=request.user)
                if key is not None:
                    activity=Activity.objects.select_for_update().filter(pk=key,user=request.user,date=workout.date,date__lte=timezone.localdate()).exclude(source="demo").first()
                    if not activity:
                        return Response({"detail":"No hay actividad propia de esa fecha."},status=400)
                    if Workout.objects.filter(linked_activity=activity).exclude(pk=workout.pk).exists():
                        return Response({"detail":"Actividad ya vinculada a otra sesión."},status=409)
                    workout.linked_activity=activity
                else:
                    workout.linked_activity=None
                workout.save(update_fields=["linked_activity"])
        except IntegrityError:
            return Response({"detail":"Actividad ya vinculada."},status=409)
        return Response(self.get_serializer(workout).data)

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

    def get_queryset(self):
        rows=super().get_queryset()
        if self.action=="list":
            from django.db.models import Count, Exists, OuterRef
            members=Event.participants.through.objects.filter(event_id=OuterRef("pk"),user_id=self.request.user.pk)
            rows=rows.annotate(attendance_count=Count("participants"),joined_for_user=Exists(members))
        return rows

    @action(detail=True,methods=["post"])
    def attendance(self,request,pk=None):
        e=self.get_object()
        body=request.data
        joined=body.get("joined") if isinstance(body,dict) else None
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
    ids=request.data.get("history_ids",[])
    if not isinstance(ids,list) or len(ids)>3 or any(type(i) is not int or not 1<=i<=9223372036854775807 for i in ids) or len(set(ids))!=len(ids):
        return Response({"detail":"Selecciona hasta tres notas distintas."},status=400)
    notes=list(CoachNote.objects.filter(user=request.user,pk__in=ids).defer("response"))
    if len(notes)!=len(ids):
        return Response({"detail":"No se encuentran todas las notas seleccionadas."},status=400)
    include_wellbeing=request.data.get("include_wellbeing",False)
    if type(include_wellbeing) is not bool:
        return Response({"detail":"Indica si deseas incluir tus sensaciones privadas."},status=400)
    today=timezone.localdate()
    context=build_context(request.user,question.strip(),task,feedback.strip(),today)
    if include_wellbeing:
        context["wellbeing"]=coach_wellbeing(request.user,today)
    context["selected_coach_notes"]=[{"date":timezone.localtime(n.created_at).date().isoformat(),"task":n.task,"summary":n.summary} for n in notes]
    # Reviewed club entries are optional additional references. Limit size and avoid exposing unpublished drafts.
    words=set(re.findall(r"\w{4,}",question.lower()))
    refs=sorted(Reference.objects.filter(reviewed=True),key=lambda r: len(words & set(re.findall(r"\w{4,}",(r.title+" "+r.tags+" "+r.summary).lower()))),reverse=True)[:3]
    context["references"]=[{"title":r.title,"url":r.url,"summary":r.summary[:1500]} for r in refs]
    return Response({"mode":"context_only","prompt":build_prompt(context),"context":context})

@api_view(["GET","POST"])
def local_coach(request):
    """Single scientific coach; no old generator or automatic writes."""
    from .local_coach import scientific_report, profile_setup, planning_review, prepare_draft, preview_draft, StaleDraftReview
    from cycling_engine import InputError
    if request.method=="GET":
        return Response(profile_setup(Profile.objects.filter(user=request.user).first()))
    body=request.data
    if isinstance(body,dict) and body.get("action") in ("training_followup","review_training_steps"):
        from .followup import report,review_steps
        try:
            if body["action"]=="training_followup":
                if set(body)!={"action"}:raise InputError("Solicitud inválida")
                result=report(request.user,timezone.localdate())
            else:
                result=review_steps(request.user,timezone.localdate(),body)
            return Response(result,headers={"Cache-Control":"no-store"})
        except InputError:
            return Response({"detail":"Revisión no válida o caducada. Vuelve a abrir el seguimiento."},status=400)
    if isinstance(body,dict) and body.get("action") in ("learning_status","grant_learning","revoke_learning","record_learning_duration"):
        from .learning_review import change
        import sqlite3
        try:
            return Response(change(request.user,timezone.localdate(),body),headers={"Cache-Control":"no-store"})
        except (InputError,OSError,ValueError,sqlite3.Error):
            return Response({"detail":"Comprueba la autorización, fecha cerrada y almacenamiento de aprendizaje."},status=400)
    if isinstance(body,dict) and body=={"action":"review_plan"}:
        return Response(planning_review(request.user,timezone.localdate()))
    if isinstance(body,dict) and body.get("action") in ("prepare_draft","preview_draft"):
        try:
            if body["action"]=="prepare_draft":
                if set(body)!={"action"}:raise InputError("Solicitud no válida")
                result=prepare_draft(request.user,timezone.localdate())
            else:
                result=preview_draft(request.user,timezone.localdate(),body)
            return Response(result,headers={"Cache-Control":"no-store"})
        except StaleDraftReview:
            return Response({"detail":"La revisión ha caducado o los datos han cambiado. Vuelve a abrir la lista."},status=409)
        except InputError:
            return Response({"detail":"Datos o confirmaciones no válidos; revisa el perfil y el historial."},status=400)
    if isinstance(body,dict) and body.get("action") in ("prepare_baseline","confirm_baseline","prepare_adaptation","preview_adaptation"):
        from .adaptive_coach import prepare_baseline,confirm_baseline,prepare_adaptation,preview_adaptation
        try:
            action=body["action"];today=timezone.localdate()
            if action in ("prepare_baseline","prepare_adaptation"):
                if set(body)!={"action"}:raise InputError("Solicitud inválida")
                result=(prepare_baseline if action=="prepare_baseline" else prepare_adaptation)(request.user,today)
            else:
                result=(confirm_baseline if action=="confirm_baseline" else preview_adaptation)(request.user,today,body)
            return Response(result,headers={"Cache-Control":"no-store"})
        except StaleDraftReview:
            return Response({"detail":"Revisión caducada, modificada o ya archivada. Vuelve a abrir la revisión."},status=409)
        except InputError:
            return Response({"detail":"Datos o confirmaciones no válidos; revisa el perfil y el historial."},status=400)
    if isinstance(body,dict) and body.get("action")=="accept_scientific_draft":
        from .scientific_acceptance import accept_scientific_draft
        try:
            return Response(accept_scientific_draft(request.user,timezone.localdate(),body),headers={"Cache-Control":"no-store"})
        except StaleDraftReview:
            return Response({"detail":"La oferta ha cambiado, caducado o tiene conflictos. Vuelve a revisar el calendario."},status=409)
        except InputError:
            return Response({"detail":"Oferta o confirmación no válida."},status=400)
    if isinstance(body,dict) and body.get("action") in ("prepare_daily","preview_daily"):
        from .daily_adaptation import prepare_daily,preview_daily
        try:
            if body["action"]=="prepare_daily":
                if set(body)!={"action"}:raise InputError("Solicitud inválida")
                result=prepare_daily(request.user,timezone.localdate())
            else:result=preview_daily(request.user,timezone.localdate(),body)
            return Response(result,headers={"Cache-Control":"no-store"})
        except StaleDraftReview:
            return Response({"detail":"Revisión diaria caducada o datos modificados."},status=409)
        except InputError:
            return Response({"detail":"Datos o confirmaciones de revisión diaria no válidos."},status=400)
    if isinstance(body,dict) and body.get("action")=="accept_daily":
        from .daily_acceptance import accept_daily
        try:
            return Response(accept_daily(request.user,timezone.localdate(),body),headers={"Cache-Control":"no-store"})
        except StaleDraftReview:
            return Response({"detail":"Adaptación caducada, modificada o ya aceptada."},status=409)
        except InputError:
            return Response({"detail":"Confirmación diaria no válida."},status=400)
    if isinstance(body,dict) and body.get("action")=="daily_joint_review":
        from .daily_review import daily_review
        if set(body) not in ({"action"},{"action","comparable_device_context_reviewed"}) or type(body.get("comparable_device_context_reviewed",False)) is not bool:
            return Response({"detail":"Solicitud no válida."},status=400)
        try:
            return Response(daily_review(request.user,timezone.localdate(),comparable_device_context_reviewed=body.get("comparable_device_context_reviewed",False)),headers={"Cache-Control":"no-store"})
        except InputError:
            return Response({"detail":"Revisión no válida."},status=400)
    if isinstance(body,dict) and body.get("action") in ("interruption_status","pause_training","start_return","finish_return"):
        from .interruption import change
        try:
            return Response(change(request.user,timezone.localdate(),body),headers={"Cache-Control":"no-store"})
        except InputError:
            return Response({"detail":"Revisa el estado, los límites y las confirmaciones de vuelta."},status=400,headers={"Cache-Control":"no-store"})
    if isinstance(body,dict) and body.get("action") in ("recovery_status","grant_recovery","revoke_recovery"):
        from django.conf import settings
        if settings.GARMIN_INDIVIDUAL_ENABLED:
            from .garmin_individual_api import permitted
            if not permitted(request):return Response({"status":"unavailable"},status=503)
        from .garmin_wellness import recovery_status,grant_recovery,revoke_recovery
        try:
            if body["action"]=="recovery_status":
                if set(body)!={"action"}:raise InputError("Solicitud inválida")
                result=recovery_status(request.user,timezone.localdate())
            elif body["action"]=="grant_recovery":
                result=grant_recovery(request.user,timezone.localdate(),body)
            else:
                result=revoke_recovery(request.user,body)
            return Response(result,headers={"Cache-Control":"no-store"})
        except InputError:
            return Response({"detail":"Revisión o consentimiento de recuperación no válido."},status=400)
    keys={"history_confirmed","ready","confirm"}
    if not isinstance(body,dict) or set(body) not in (set(),keys,keys|{"plan"}):
        return Response({"detail":"Solicitud de análisis no válida."},status=400)
    if body and any(type(body.get(k)) is not bool for k in keys):
        return Response({"detail":"Confirmaciones no válidas."},status=400)
    if body.get("confirm") is True or "plan" in body:
        return Response({"detail":"El guardado está desactivado; la consulta de borradores exige una revisión individual."},status=409)
    return Response(scientific_report(request.user,timezone.localdate()))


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
        if days not in (30,90,365):
            raise ValueError()
    except (ValueError,TypeError):
        return Response({"detail":"Intervalo válido: 30, 90 o 365 días."},status=400)
    today=timezone.localdate()
    # Limit history on low-memory hardware; one year is the import pilot maximum.
    activities=Activity.objects.filter(user=request.user,date__range=(today-timezone.timedelta(days=364),today)).order_by("date","id")
    history=list(FTPRecord.objects.filter(user=request.user,date__lte=today))
    hr_history=list(HRThresholdRecord.objects.filter(user=request.user,date__lte=today))
    activities=list(activities)
    result=performance(activities,history,today,days)
    from .heart_rate import hr_metrics
    result["heart_rate"]=hr_metrics(activities,hr_history,today,days)
    start=today-timezone.timedelta(days=days-1)
    workouts=list(Workout.objects.filter(user=request.user,date__range=(today-timezone.timedelta(days=364),today)).select_related("linked_activity").defer("linked_activity__power_summary","linked_activity__heart_rate_summary"))
    planned=[w for w in workouts if start<=w.date<=today]
    result["advanced"]=advanced_analytics(activities,history,hr_history,workouts,today,days)
    result["observed_records"]=observed_records(activities,today)
    from .calendar import calendar_summary
    result["adherence"]=calendar_summary(list(planned),[a for a in activities if a.date>=start],today)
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

@api_view(["GET"])
def training_calendar(request):
    from datetime import date
    from .calendar import calendar_summary
    try:
        start=date.fromisoformat(request.query_params["start"])
        end=date.fromisoformat(request.query_params["end"])
        if not 0<=(end-start).days<=41:
            raise ValueError()
    except (KeyError,ValueError,TypeError):
        return Response({"detail":"Indica start y end ISO, hasta 42 días inclusive."},status=400)
    today=timezone.localdate()
    workouts=list(Workout.objects.filter(user=request.user,date__range=(start,end)).select_related("linked_activity").defer("linked_activity__power_summary","linked_activity__heart_rate_summary"))
    activities=list(Activity.objects.filter(user=request.user,date__range=(start,end)).defer("power_summary","heart_rate_summary"))
    competitions=Competition.objects.filter(user=request.user,date__range=(start,end))
    blocks=SeasonBlock.objects.filter(user=request.user,start__lte=end,end__gte=start)
    profile=Profile.objects.filter(user=request.user).first()
    return Response({
        "start":str(start),"end":str(end),"today":str(today),
        "workouts":WorkoutSerializer(workouts,many=True).data,
        "activities":[{"id":a.pk,"date":str(a.date),"title":a.title,"minutes":a.minutes,"source":a.source,"distance_km":a.distance_km} for a in activities],
        "competitions":CompetitionSerializer(competitions,many=True).data,
        "blocks":SeasonBlockSerializer(blocks,many=True).data,
        "rest_days":profile.rest_days if profile else [],
        "summary":calendar_summary(workouts,activities,today),
    })
