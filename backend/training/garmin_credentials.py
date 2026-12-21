"""Internal owner-bound Garmin credential vault. No HTTP, no scheduled import.

The caller must authenticate the local user; this is not an authentication
interface. Provider verification uses the existing PersonalAPI handshake.
"""
import hmac
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import timedelta

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .garmin_personal import PersonalAPI, GarminError, GarminHTTPError, valid_key
from .garmin_queue import lock
from .maintenance import private_dir, private_file

FRESH_FOR = timedelta(hours=24)
FORMAT = b"arroyobeers-garmin-individual-v1:"
FILE = re.compile(r"[1-9][0-9]*\.vault")
GEN = re.compile(r"[0-9a-f]{64}")


class CredentialError(Exception):
    """Fixed public-safe message only."""


def owner(user):
    if type(getattr(user,"pk",None)) is not int or user.pk <= 0:
        raise CredentialError("Cuenta no disponible.")
    u = get_user_model().objects.filter(pk=user.pk,is_active=True,is_superuser=False).first()
    if u is None or u.username.lower()=="demo" or u.date_joined!=user.date_joined:
        raise CredentialError("Cuenta no disponible.")
    return u


def storage(*,allow_disabled=False):
    if settings.DEBUG or (not allow_disabled and not settings.GARMIN_INDIVIDUAL_ENABLED):
        raise CredentialError("Conexión individual deshabilitada.")
    root=Path(settings.GARMIN_INDIVIDUAL_ROOT)
    keyfile=Path(settings.GARMIN_INDIVIDUAL_KEY_FILE)
    try:
        if not root.is_absolute() or not keyfile.is_absolute():
            raise ValueError()
        if root.resolve()!=root or keyfile.resolve()!=keyfile or root in keyfile.parents:
            raise ValueError()
        if keyfile == root or not root.exists():
            raise ValueError()
        private_dir(root)
        private_file(keyfile)
        if keyfile.stat().st_nlink!=1 or keyfile.stat().st_size!=32:
            raise ValueError()
        key=keyfile.read_bytes()
        if len(key)!=32:
            raise ValueError()
        return root,key
    except (OSError,ValueError):
        raise CredentialError("Almacén privado no disponible.") from None


def binding(user):
    return str(user.pk)+":"+user.date_joined.isoformat()


def path_for(root,uid):
    return root/f"{uid}.vault"


def read(root,key,uid):
    p=path_for(root,uid)
    try:
        private_file(p)
        if p.stat().st_nlink!=1 or not 29<=p.stat().st_size<=16384:
            raise ValueError()
        data=p.read_bytes()
        row=json.loads(AESGCM(key).decrypt(data[:12],data[12:],FORMAT+str(uid).encode()))
        if (set(row)!={"binding","generation","api_key","checked_at","state"}
            or not isinstance(row["binding"],str) or not GEN.fullmatch(row["generation"])
            or not valid_key(row["api_key"]) or row["state"] not in ("verified","rejected","retry")
            or parse_datetime(row["checked_at"]) is None
            or not timezone.is_aware(parse_datetime(row["checked_at"]))):
            raise ValueError()
        return row
    except FileNotFoundError:
        # A dangling symlink is not an absent credential.
        if not p.is_symlink():
            return None
        raise CredentialError("Almacén privado incoherente.") from None
    except (OSError,ValueError,TypeError,KeyError,InvalidTag):
        raise CredentialError("Almacén privado incoherente.") from None


def fsync_dir(root):
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def write(root,key,uid,row):
    nonce=os.urandom(12)
    data=nonce+AESGCM(key).encrypt(nonce,json.dumps(row,separators=(",",":")).encode(),
                                  FORMAT+str(uid).encode())
    fd,tmp=tempfile.mkstemp(prefix=".credential-",dir=root)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path_for(root,uid))
        fsync_dir(root)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def own_row(root,key,user):
    row=read(root,key,user.pk)
    if row and row["binding"]!=binding(user):
        raise CredentialError("Vinculación de cuenta incoherente.")
    return row


def safe_status(row):
    if row is None:
        return {"status":"not_connected","show_key_input":True,"can_recheck":False}
    state=row["state"]
    checked=parse_datetime(row["checked_at"])
    age=timezone.now()-checked
    if state=="verified" and not timedelta(0)<=age<FRESH_FOR:
        state="verification_due"
    return {"status":state,"show_key_input":state=="rejected",
            "can_recheck":True,"last_checked_at":row["checked_at"]}


def status(user):
    u=owner(user)
    root,key=storage()
    with lock(root,f"{u.pk}.lock"):
        return safe_status(own_row(root,key,owner(u)))


def provider_check(api_key):
    try:
        PersonalAPI(api_key).authenticate()
        return "verified"
    except GarminHTTPError as exc:
        # Authentication endpoint only; do not treat outages/rate limits as bad keys.
        return "rejected" if exc.code in (401,403) else "retry"
    except GarminError:
        return "retry"


def ensure_unique(root,key,u,api_key):
    # Runs under the global lock. Compare actual token bytes only; different
    # credentials for the same provider account cannot be identified here.
    for p in root.iterdir():
        if not FILE.fullmatch(p.name) or p==path_for(root,u.pk):
            continue
        row=read(root,key,int(p.stem))
        if row is None:
            raise CredentialError("Almacén privado incoherente.")
        if hmac.compare_digest(row["api_key"],api_key):
            raise CredentialError("La clave no está disponible para esta cuenta.")


def connect(user,api_key,*,own_account_confirmed=False,same_account_confirmed=False):
    """Verify before committing; failed replacement preserves existing connection."""
    if own_account_confirmed is not True or not valid_key(api_key):
        raise CredentialError("Confirma tu cuenta e introduce una clave válida.")
    u=owner(user)
    root,key=storage()
    with lock(root,f"{u.pk}.lock"):
        return connect_locked(root,key,u,api_key,same_account_confirmed=same_account_confirmed)


def connect_locked(root,key,u,api_key,*,same_account_confirmed=False):
    """Trusted worker: caller holds owner's vault lock."""
    u=owner(u)
    previous=own_row(root,key,u)
    from .models import Activity
    if (previous is None or not hmac.compare_digest(previous["api_key"],api_key)) and same_account_confirmed is not True:
        if Activity.objects.filter(user=u,source="garmin").exists():
            raise CredentialError("Confirma que corresponde a la misma cuenta del historial.")
    with lock(root,"registry.lock"):
        ensure_unique(root,key,u,api_key)
    state=provider_check(api_key)
    if state!="verified":
        return {"status":state,"saved":False}
    u=owner(u)
    with lock(root,"registry.lock"):
        ensure_unique(root,key,u,api_key)
        row={"binding":binding(u),"generation":os.urandom(32).hex(),
             "api_key":api_key,"state":state,"checked_at":timezone.now().isoformat()}
        write(root,key,u.pk,row)
    return {**safe_status(row),"saved":True}


def recheck(user):
    u=owner(user)
    root,key=storage()
    with lock(root,f"{u.pk}.lock"):
        return recheck_locked(root,key,u)


def recheck_locked(root,key,u):
    """Trusted worker: caller holds owner's vault lock."""
    row=own_row(root,key,owner(u))
    if row is None:
        return safe_status(None)
    row["state"]=provider_check(row["api_key"])
    row["checked_at"]=timezone.now().isoformat()
    owner(u)
    with lock(root,"registry.lock"):
        write(root,key,u.pk,row)
    return safe_status(row)


def disconnect(user,*,explicit_confirmation=False):
    if explicit_confirmation is not True:
        raise CredentialError("Confirma la desconexión.")
    u=owner(user)
    root,key=storage(allow_disabled=True)
    with lock(root,f"{u.pk}.lock"):
        return disconnect_locked(root,key,u)


def disconnect_locked(root,key,u):
    """Trusted worker: caller holds owner's vault lock."""
    with lock(root,"registry.lock"):
        own_row(root,key,owner(u))
        path_for(root,u.pk).unlink(missing_ok=True)
        fsync_dir(root)
    return {**safe_status(None),"live_credential_removed":True,
            "backups_erased":False,"provider_key_revoked":False}
