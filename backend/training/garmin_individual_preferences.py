"""Independent, generation-bound opt-ins for scheduled import and FIT capture."""
import hashlib
import hmac
import json
import os
import tempfile
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import garmin_credentials as vault
from .garmin_queue import lock
from .maintenance import private_file

SCOPES=("periodic","series")
INTERVAL=timedelta(hours=1)


def path(root,uid):
    return root/f"{uid}.preferences"


def signature(key,body):
    return hmac.new(key,b"individual-preferences-v1:"+json.dumps(body,sort_keys=True,separators=(",",":")).encode(),hashlib.sha256).hexdigest()


def read(root,key,u):
    p=path(root,u.pk)
    try:
        private_file(p)
        if p.stat().st_nlink!=1 or p.stat().st_size>4096:raise ValueError()
        record=json.loads(p.read_text())
        if set(record)!={"data","mac"} or not hmac.compare_digest(record["mac"],signature(key,record["data"])):
            raise ValueError()
        d=record["data"]
        if (set(d)!={"binding","generation","periodic","series","last_queued"}
            or d["binding"]!=vault.binding(u) or not vault.GEN.fullmatch(d["generation"])
            or any(type(d[s]) is not bool for s in SCOPES)
            or (d["last_queued"] is not None and not timezone.is_aware(parse_datetime(d["last_queued"])))):
            raise ValueError()
        return d
    except FileNotFoundError:
        if not p.is_symlink():return None
        raise vault.CredentialError("Preferencias incoherentes.") from None
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        raise vault.CredentialError("Preferencias incoherentes.") from None


def write(root,key,u,d):
    fd,tmp=tempfile.mkstemp(prefix=".preferences-",dir=root)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump({"data":d,"mac":signature(key,d)},f);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path(root,u.pk))
        vault.fsync_dir(root)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def active(root,key,u):
    from .garmin_individual import cancellation_pending
    d=read(root,key,u)
    row=vault.own_row(root,key,u)
    if row is None or cancellation_pending(root,u) or d is None or d["generation"]!=row["generation"]:
        return None
    return d


def status(user):
    u=vault.owner(user);root,key=vault.storage()
    d=active(root,key,u)
    return {s:bool(d and d[s]) for s in SCOPES}


def set_scope(user,scope,enabled,*,confirmed=False):
    from .garmin_individual import cancellation_pending,Busy
    if scope not in SCOPES or type(enabled) is not bool or confirmed is not True:
        raise vault.CredentialError("Confirmación separada requerida.")
    u=vault.owner(user);root,key=vault.storage()
    with lock(root,f"{u.pk}.preferences.lock",blocking=False) as free:
        if not free:raise Busy("Procesamiento de archivo en curso.")
        row=vault.own_row(root,key,u)
        d=read(root,key,u)
        if row is None or cancellation_pending(root,u):
            if enabled:raise vault.CredentialError("Conecta primero Garmin.")
            if d:
                d[scope]=False;write(root,key,u,d)
            return status(u)
        if enabled and row["state"]=="rejected":raise vault.CredentialError("Revisa la conexión.")
        if enabled and scope=="series":
            from .activity_series import prepare_key
            prepare_key(u.pk)
        if d is None or d["generation"]!=row["generation"]:
            d={"binding":vault.binding(u),"generation":row["generation"],"periodic":False,"series":False,"last_queued":None}
        if scope=="periodic" and enabled and not d["periodic"]:d["last_queued"]=None
        d[scope]=enabled
        write(root,key,u,d)
        return status(u)


def due(root,key,u):
    d=active(root,key,u)
    return bool(d and d["periodic"] and (d["last_queued"] is None or
            timezone.now()-parse_datetime(d["last_queued"])>=INTERVAL))


def mark_queued(root,key,u):
    with lock(root,f"{u.pk}.preferences.lock"):
        d=active(root,key,u)
        if d and d["periodic"]:
            d["last_queued"]=timezone.now().isoformat()
            write(root,key,u,d)


def capture_hook(root,key,u):
    """Existing series encryption; no retroactive downloads in this path."""
    from .activity_series import prepare_key,capture,SeriesError
    d=active(root,key,u)
    if not d or not d["series"]:return None
    archive_key=prepare_key(u.pk)
    generation=d["generation"]
    def store(activity,raw):
        with lock(root,f"{u.pk}.preferences.lock"):
            current=active(root,key,vault.owner(u))
            if not current or not current["series"] or current["generation"]!=generation:
                raise SeriesError("series consent revoked")
            status=capture(activity,u.pk,raw,archive_key,settings.TIME_ZONE)
            if status=="inserted":
                # Optional calculated cache. Failure never invalidates the archived FIT.
                try:
                    from .archived_quality import cached_evidence
                    from .models import ActivitySeries
                    row=ActivitySeries.objects.select_related("activity").get(activity_id=activity.pk,activity__user_id=u.pk)
                    cached_evidence(row,archive_key,write_cache=True)
                except Exception:
                    import logging
                    logging.getLogger(__name__).warning("FIT diagnostic cache pending; retry in the audit.")
            return status
    return store
