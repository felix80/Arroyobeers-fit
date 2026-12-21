"""Token-authenticated HTTPS entry points, never contacting Garmin inline."""
from django.conf import settings
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework.decorators import api_view, authentication_classes, parser_classes, throttle_classes
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.authtoken.models import Token

from .authentication import ExpiringTokenAuthentication
from . import garmin_individual as jobs
from .garmin_credentials import CredentialError


class GarminIndividualThrottle(UserRateThrottle):
    scope="garmin_individual"


def permitted(request):
    return (settings.GARMIN_INDIVIDUAL_ENABLED and not settings.DEBUG
            and request.is_secure() and isinstance(request.auth,Token)
            and request.user.is_active and not request.user.is_superuser
            and request.user.username.lower()!="demo")


def unavailable():
    return Response({"status":"unavailable"},status=503)


def perform(fn,*,code=200):
    try:
        result=fn()
        return Response(result,status=202 if result.get("status")=="disconnect_pending" else code)
    except jobs.Busy:return Response({"status":"busy","message":"Hay una operación pendiente o en curso. Reintenta más tarde."},status=409)
    except CredentialError:return Response({"status":"unavailable","message":"Revisa la conexión Garmin o consulta al administrador."},status=409)
    except (OSError,ValueError,TypeError):return unavailable()


@sensitive_post_parameters()
@api_view(["GET","POST","DELETE"])
@authentication_classes([ExpiringTokenAuthentication])
@parser_classes([JSONParser])
@throttle_classes([GarminIndividualThrottle])
def connection(request):
    if not permitted(request):return unavailable()
    if request.query_params:return Response({"status":"invalid"},status=400)
    if request.method=="GET":
        return perform(lambda:jobs.connection_status(request.user))
    body=request.data
    if not isinstance(body,dict):return Response({"status":"invalid"},status=400)
    if request.method=="DELETE":
        if set(body)!={"confirm"} or body["confirm"] is not True:
            return Response({"status":"invalid"},status=400)
        return perform(lambda:jobs.disconnect(request.user,explicit_confirmation=True))
    if set(body)=={"operation"} and body["operation"]=="recheck":
        return perform(lambda:jobs.enqueue(request.user,"recheck"),code=202)
    if set(body) in ({"operation","api_key","own_account_confirmed"},{"operation","api_key","own_account_confirmed","same_account_confirmed"}) and body["operation"]=="connect":
        from .garmin_personal import valid_key
        if body["own_account_confirmed"] is True and valid_key(body["api_key"]) and type(body.get("same_account_confirmed",False)) is bool:
            return perform(lambda:jobs.enqueue(request.user,"connect",candidate=body["api_key"],own_account_confirmed=True,same_account_confirmed=body.get("same_account_confirmed",False)),code=202)
    return Response({"status":"invalid"},status=400)


def history_response(request):
    if not permitted(request):return unavailable()
    if request.query_params or (request.method=="POST" and request.data):
        return Response({"status":"invalid"},status=400)
    if request.method=="POST":
        return perform(lambda:jobs.enqueue(request.user,"sync"),code=202)
    return perform(lambda:jobs.history_status(request.user))


@api_view(["GET","POST"])
@authentication_classes([ExpiringTokenAuthentication])
@parser_classes([JSONParser])
@throttle_classes([GarminIndividualThrottle])
def preferences(request):
    if not permitted(request):return unavailable()
    if request.query_params:return Response({"status":"invalid"},status=400)
    from . import garmin_individual_preferences as prefs
    if request.method=="GET":return perform(lambda:prefs.status(request.user))
    body=request.data
    if (not isinstance(body,dict) or set(body)!={"scope","enabled","confirm"}
        or body["scope"] not in prefs.SCOPES or type(body["enabled"]) is not bool
        or body["confirm"] is not True):
        return Response({"status":"invalid"},status=400)
    return perform(lambda:prefs.set_scope(request.user,body["scope"],body["enabled"],confirmed=True))


@api_view(["GET","POST","DELETE"])
@authentication_classes([ExpiringTokenAuthentication])
@parser_classes([JSONParser])
@throttle_classes([GarminIndividualThrottle])
def recovery(request):
    if not permitted(request):return unavailable()
    if request.query_params:return Response({"status":"invalid"},status=400)
    from django.utils import timezone
    from .garmin_wellness import recovery_status,grant_recovery,revoke_recovery
    from cycling_engine import InputError
    try:
        if request.method=="GET":return Response(recovery_status(request.user,timezone.localdate()))
        body=request.data
        if not isinstance(body,dict):return Response({"status":"invalid"},status=400)
        if request.method=="POST" and body=={"consent":True,"own_account":True} and all(v is True for v in body.values()):
            return Response(grant_recovery(request.user,timezone.localdate(),{"action":"grant_recovery",**body}))
        if request.method=="DELETE" and set(body)=={"confirm"} and body["confirm"] is True:
            return Response(revoke_recovery(request.user,{"action":"revoke_recovery",**body}))
        return Response({"status":"invalid"},status=400)
    except (InputError,OSError,ValueError,TypeError):
        return Response({"status":"unavailable"},status=409)
