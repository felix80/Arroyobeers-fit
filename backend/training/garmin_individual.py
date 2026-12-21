"""Owner-scoped encrypted asynchronous jobs; bounded serial worker.

No provider network from HTTP handlers. Individual mode never falls back
to the legacy configuration. Wellness authorization is deliberately separate.
"""
from datetime import timedelta
import json
import os
import re
import tempfile
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import garmin_credentials as vault
from .garmin_personal import PersonalAPI, GarminError, GarminHTTPError, valid_key, sync
from .garmin_queue import COUNTS, lock
from .maintenance import private_dir, private_file

JOB_NAME=re.compile(r"([1-9][0-9]*)\.job")
OPS=("connect","recheck","sync")
PENDING=("queued","running")
TERMINAL=("completed","partial","rejected","retry","unavailable","cancelled")
QUEUE_TTL=timedelta(hours=1)
ATTEMPT_INTERVAL=timedelta(seconds=30)
RUN_SECONDS=300


class Busy(vault.CredentialError):
    pass


def job_path(root,uid):
    return root/f"{uid}.job"


def aad(uid):
    return b"arroyobeers-garmin-job-v1:"+str(uid).encode()


def stamp():
    return timezone.now().isoformat()


def read_job(root,key,uid):
    p=job_path(root,uid)
    try:
        private_file(p)
        if p.stat().st_nlink!=1 or not 29<=p.stat().st_size<=16384:
            raise ValueError()
        data=p.read_bytes()
        j=json.loads(AESGCM(key).decrypt(data[:12],data[12:],aad(uid)))
        if set(j)!={"binding","operation","status","submitted","updated","generation","candidate","counts"}:
            raise ValueError()
        if (j["operation"] not in OPS or j["status"] not in PENDING+TERMINAL
            or not isinstance(j["binding"],str)
            or any(not timezone.is_aware(parse_datetime(j[k])) for k in ("submitted","updated"))
            or (j["generation"] is not None and not vault.GEN.fullmatch(j["generation"]))
            or set(j["counts"])!=set(COUNTS)
            or any(type(v) is not int or v<0 for v in j["counts"].values())
            or (j["candidate"] is not None and not valid_key(j["candidate"]))
            or (j["candidate"] is not None and (j["operation"]!="connect" or j["status"]!="queued"))):
            raise ValueError()
        return j
    except FileNotFoundError:
        if not p.is_symlink():return None
        raise vault.CredentialError("Cola privada incoherente.") from None
    except (OSError,ValueError,TypeError,KeyError,AttributeError,InvalidTag):
        raise vault.CredentialError("Cola privada incoherente.") from None


def write_job(root,key,uid,j):
    nonce=os.urandom(12)
    data=nonce+AESGCM(key).encrypt(nonce,json.dumps(j,separators=(",",":")).encode(),aad(uid))
    fd,tmp=tempfile.mkstemp(prefix=".individual-job-",dir=root)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,job_path(root,uid))
        vault.fsync_dir(root)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def own_job(root,key,u):
    j=read_job(root,key,u.pk)
    if j and j["binding"]!=vault.binding(u):
        raise vault.CredentialError("Vinculación de solicitud incoherente.")
    return j


def public_job(j):
    if not j:return {"status":"idle"}
    return {k:j[k] for k in ("status","operation","updated","counts")}


def finish(root,key,uid,j,status,counts=None):
    j={**j,"status":status,"updated":stamp(),"candidate":None}
    if counts is not None:
        j["counts"]={k:counts.get(k,0) for k in COUNTS}
    write_job(root,key,uid,j)
    return j


def current_job(root,key,u):
    j=own_job(root,key,u)
    if j and j["status"]=="running":
        # Read-only status; owner lock held throughout actual worker job.
        with lock(root,f"{u.pk}.lock",blocking=False) as free:
            if free:
                j=own_job(root,key,u)
                if j and j["status"]=="running":
                    j=finish(root,key,u.pk,j,"partial")
    return j


def connection_status(user):
    u=vault.owner(user)
    root,key=vault.storage()
    j=current_job(root,key,u)
    return {**vault.safe_status(vault.own_row(root,key,u)),"job":public_job(j)}


def history_status(user):
    u=vault.owner(user)
    root,key=vault.storage()
    j=current_job(root,key,u)
    return public_job(j if j and j["operation"]=="sync" else None)


def enqueue(user,operation,*,candidate=None,own_account_confirmed=False):
    if operation not in OPS or (operation=="connect" and
       (own_account_confirmed is not True or not valid_key(candidate))) or (operation!="connect" and candidate is not None):
        raise vault.CredentialError("Solicitud inválida.")
    u=vault.owner(user)
    root,key=vault.storage()
    with lock(root,f"{u.pk}.lock",blocking=False) as free:
        if not free:raise Busy("Hay una operación en curso.")
        u=vault.owner(u)
        j=own_job(root,key,u)
        row=vault.own_row(root,key,u)
        if j and j["status"]=="queued" and timedelta(0)<=timezone.now()-parse_datetime(j["submitted"])<QUEUE_TTL:
            if j["operation"]==operation and operation!="connect":return public_job(j)
            raise Busy("Hay una solicitud pendiente.")
        if j and j["status"]=="running":
            j=finish(root,key,u.pk,j,"partial")
        if operation in ("connect","recheck") and j and j["operation"] in ("connect","recheck"):
            if timezone.now()-parse_datetime(j["submitted"])<ATTEMPT_INTERVAL:
                raise Busy("Espera antes de reintentar la verificación.")
        if operation!="connect" and row is None:
            raise vault.CredentialError("Conecta primero tu cuenta Garmin.")
        if operation=="sync" and row["state"]=="rejected":
            raise vault.CredentialError("Revisa la conexión Garmin.")
        j={"binding":vault.binding(u),"operation":operation,"status":"queued",
           "submitted":stamp(),"updated":stamp(),"generation":row["generation"] if row else None,
           "candidate":candidate,"counts":{k:0 for k in COUNTS}}
        write_job(root,key,u.pk,j)
        return public_job(j)


def disconnect(user,*,explicit_confirmation=False):
    if explicit_confirmation is not True:raise vault.CredentialError("Confirma la desconexión.")
    u=vault.owner(user)
    root,key=vault.storage(allow_disabled=True)
    with lock(root,f"{u.pk}.lock",blocking=False) as free:
        if not free:raise Busy("Hay una operación en curso. Reintenta al terminar.")
        u=vault.owner(u)
        j=own_job(root,key,u)
        if j:finish(root,key,u.pk,j,"cancelled")
        return vault.disconnect_locked(root,key,u)


class BoundedClient:
    def __init__(self,client,guard):
        self.client,self.guard=client,guard
    def search(self,*args,**kwargs):
        self.guard()
        result=self.client.search(*args,**kwargs)
        self.guard()
        return result
    def download(self,*args,**kwargs):
        self.guard()
        result=self.client.download(*args,**kwargs)
        self.guard()
        return result


def run_one(root,key,uid):
    with lock(root,f"{uid}.lock",blocking=False) as free:
        if not free:return "busy"
        j=read_job(root,key,uid)
        if not j:return "idle"
        if j["status"]=="running":
            finish(root,key,uid,j,"partial")
            return "partial"
        if j["status"]!="queued":return "idle"
        u=get_user_model().objects.filter(pk=uid,is_active=True,is_superuser=False).first()
        if (u is None or u.username.lower()=="demo" or j["binding"]!=vault.binding(u)
            or not timedelta(0)<=timezone.now()-parse_datetime(j["submitted"])<QUEUE_TTL):
            finish(root,key,uid,j,"cancelled")
            return "cancelled"
        candidate=j["candidate"]
        j=finish(root,key,uid,j,"running") # discard pending key from disk before provider call
        counts={}
        try:
            row=vault.own_row(root,key,u)
            if (row["generation"] if row else None)!=j["generation"]:
                raise vault.CredentialError("Conexión modificada.")
            if j["operation"]=="connect":
                result=vault.connect_locked(root,key,u,candidate)
                state="completed" if result.get("saved") else result["status"]
            elif j["operation"]=="recheck":
                result=vault.recheck_locked(root,key,u)
                state="completed" if result["status"]=="verified" else result["status"]
            else:
                if row is None or row["state"]=="rejected":raise vault.CredentialError("Conexión no disponible.")
                client=PersonalAPI(row["api_key"])
                deadline=time.monotonic()+RUN_SECONDS
                def guard():
                    vault.owner(u)
                    if time.monotonic()>=deadline:raise GarminError("Límite temporal del lote.")
                try:
                    guard()
                    client.authenticate()
                    guard()
                except GarminHTTPError as exc:
                    row["state"]="rejected" if exc.code in (401,403) else "retry"
                    row["checked_at"]=stamp()
                    with lock(root,"registry.lock"):vault.write(root,key,uid,row)
                    raise
                except GarminError:
                    row["state"]="retry";row["checked_at"]=stamp()
                    with lock(root,"registry.lock"):vault.write(root,key,uid,row)
                    raise
                row["state"]="verified";row["checked_at"]=stamp()
                with lock(root,"registry.lock"):vault.write(root,key,uid,row)
                def progress(values):
                    nonlocal counts,j
                    guard()
                    counts=values
                    j=finish(root,key,uid,j,"running",counts)
                counts=sync(BoundedClient(client,guard),u,days=None,on_progress=progress)
                state="partial" if counts.get("skipped") else "completed"
            if state not in TERMINAL:state="unavailable"
        except (vault.CredentialError,GarminError):
            state="partial" if j["operation"]=="sync" else "unavailable"
        except Exception:
            # Do not expose provider exceptions or any arguments in job status.
            state="partial" if j["operation"]=="sync" else "unavailable"
        finish(root,key,uid,j,state,counts)
        return state


def run_pending(max_jobs=20):
    if type(max_jobs) is not int or not 1<=max_jobs<=20:raise ValueError("Invalid job limit.")
    root,key=vault.storage()
    totals={}
    with lock(root,"individual-worker.lock",blocking=False) as free:
        if not free:return {"busy":1}
        entries=[]
        for p in root.iterdir():
            match=JOB_NAME.fullmatch(p.name)
            if not match:continue
            uid=int(match.group(1))
            try:
                j=read_job(root,key,uid)
                if j and j["status"] in PENDING:entries.append((j["submitted"],uid))
            except vault.CredentialError:
                totals["unavailable"]=totals.get("unavailable",0)+1
        for _,uid in sorted(entries)[:max_jobs]:
            try:state=run_one(root,key,uid)
            except (vault.CredentialError,OSError,ValueError):state="unavailable"
            totals[state]=totals.get(state,0)+1
    return totals
