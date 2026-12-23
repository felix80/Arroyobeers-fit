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
from .garmin_personal import PersonalAPI, GarminError, GarminHTTPError, GarminTransientError, valid_key, sync
from .garmin_queue import COUNTS, lock
from .maintenance import private_dir, private_file

JOB_NAME=re.compile(r"([1-9][0-9]*)\.job")
OPS=("connect","recheck","sync","recent")
SYNC_OPS=("sync","recent")
PENDING=("queued","running")
TERMINAL=("completed","partial","rejected","retry","unavailable","cancelled")
QUEUE_TTL=timedelta(hours=1)
SYNC_QUEUE_TTL=timedelta(hours=24)
ATTEMPT_INTERVAL=timedelta(seconds=30)
RUN_SECONDS=300
DOWNLOADS_PER_TURN=25
RETRY_DELAYS=(120,600,1800)
CANCEL_NAME=re.compile(r"([1-9][0-9]*)\.cancel")


class Busy(vault.CredentialError):
    pass


class Cancelled(Exception):
    pass


class YieldBatch(Exception):
    pass


def cancellation_path(root,uid):
    return root/f"{uid}.cancel"


def read_cancellation(root,uid):
    p=cancellation_path(root,uid)
    try:
        private_file(p)
        if p.stat().st_nlink!=1 or p.stat().st_size>512:raise ValueError()
        d=json.loads(p.read_text())
        if set(d)!={"binding"} or not isinstance(d["binding"],str):
            raise ValueError()
        return d["binding"]
    except FileNotFoundError:
        if not p.is_symlink():return None
        raise vault.CredentialError("Cancelación incoherente.") from None
    except (OSError,ValueError,TypeError):
        raise vault.CredentialError("Cancelación incoherente.") from None


def request_cancellation(root,u):
    # Separate short lock: never wait for provider network while accepting a request.
    with lock(root,f"{u.pk}.cancel.lock"):
        old=read_cancellation(root,u.pk)
        if old is not None and old!=vault.binding(u):
            raise vault.CredentialError("Cancelación incoherente.")
        fd,tmp=tempfile.mkstemp(prefix=".cancel-",dir=root)
        try:
            with os.fdopen(fd,"w") as f:
                json.dump({"binding":vault.binding(u)},f);f.flush();os.fsync(f.fileno())
            os.replace(tmp,cancellation_path(root,u.pk))
            vault.fsync_dir(root)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)


def cancellation_pending(root,u):
    marker=read_cancellation(root,u.pk)
    if marker is not None and marker!=vault.binding(u):
        raise vault.CredentialError("Cancelación incoherente.")
    return marker is not None


def settle_cancellation(root,key,u):
    # Caller holds owner lock. Do not remove the marker until credential
    # and queued candidate have both been removed.
    with lock(root,f"{u.pk}.cancel.lock"):
        if not cancellation_pending(root,u):return None
        j=own_job(root,key,u)
        if j:finish(root,key,u.pk,j,"cancelled")
        result=vault.disconnect_locked(root,key,u)
        cancellation_path(root,u.pk).unlink()
        vault.fsync_dir(root)
        return result



def job_path(root,uid):
    return root/f"{uid}.job"


def aad(uid):
    return b"arroyobeers-garmin-job-v1:"+str(uid).encode()


def stamp():
    return timezone.now().isoformat()


def queue_fresh(j):
    ttl=SYNC_QUEUE_TTL if j["operation"] in SYNC_OPS else QUEUE_TTL
    return timedelta(0)<=timezone.now()-parse_datetime(j["submitted"])<ttl


def read_job(root,key,uid):
    p=job_path(root,uid)
    try:
        private_file(p)
        if p.stat().st_nlink!=1 or not 29<=p.stat().st_size<=16384:
            raise ValueError()
        data=p.read_bytes()
        j=json.loads(AESGCM(key).decrypt(data[:12],data[12:],aad(uid)))
        fields={"binding","operation","status","submitted","updated","generation","candidate","counts"}
        optional={"same_account_confirmed","retry_at","attempts","prior_imported","prior_linked"}
        if not fields<=set(j)<=fields|optional:raise ValueError()
        j.setdefault("retry_at",None)
        for k in ("attempts","prior_imported","prior_linked"):
            j.setdefault(k,0)
            if type(j[k]) is not int or j[k]<0:raise ValueError()
        if j["attempts"]>len(RETRY_DELAYS) or (j["retry_at"] is not None and
            (j["operation"] not in SYNC_OPS or j["status"]!="queued" or not timezone.is_aware(parse_datetime(j["retry_at"])))):raise ValueError()
        j.setdefault("same_account_confirmed",False)
        if type(j["same_account_confirmed"]) is not bool:raise ValueError()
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
    result={k:j[k] for k in ("status","operation","updated","counts")}
    if j.get("retry_at"):result["retry_at"]=j["retry_at"]
    # New and linked count across turns; existing/skipped are latest enumeration.
    if j["operation"] in SYNC_OPS:result["counts_scope"]="new_cumulative_existing_latest"
    return result


def finish(root,key,uid,j,status,counts=None):
    j={**j,"status":status,"updated":stamp(),"candidate":None}
    if status!="queued":j["retry_at"]=None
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
    if cancellation_pending(root,u):
        return {"status":"disconnect_pending","show_key_input":False,"can_recheck":False,"job":public_job(j)}
    return {**vault.safe_status(vault.own_row(root,key,u)),"job":public_job(j)}


def history_status(user):
    u=vault.owner(user)
    root,key=vault.storage()
    j=current_job(root,key,u)
    return public_job(j if j and j["operation"] in SYNC_OPS else None)


def enqueue(user,operation,*,candidate=None,own_account_confirmed=False,same_account_confirmed=False):
    if type(same_account_confirmed) is not bool or operation not in OPS or (operation=="connect" and
       (own_account_confirmed is not True or not valid_key(candidate))) or (operation!="connect" and candidate is not None):
        raise vault.CredentialError("Solicitud inválida.")
    u=vault.owner(user)
    root,key=vault.storage()
    with lock(root,f"{u.pk}.lock",blocking=False) as free:
        if not free:raise Busy("Hay una operación en curso.")
        u=vault.owner(u)
        if cancellation_pending(root,u):raise Busy("Desconexión pendiente.")
        j=own_job(root,key,u)
        row=vault.own_row(root,key,u)
        if j and j["status"]=="queued" and queue_fresh(j):
            if j["operation"]==operation and operation!="connect":return public_job(j)
            raise Busy("Hay una solicitud pendiente.")
        if j and j["status"]=="running":
            j=finish(root,key,u.pk,j,"partial")
        if operation in ("connect","recheck") and j and j["operation"] in ("connect","recheck"):
            if timezone.now()-parse_datetime(j["submitted"])<ATTEMPT_INTERVAL:
                raise Busy("Espera antes de reintentar la verificación.")
        if operation!="connect" and row is None:
            raise vault.CredentialError("Conecta primero tu cuenta Garmin.")
        if operation in SYNC_OPS and row["state"]=="rejected":
            raise vault.CredentialError("Revisa la conexión Garmin.")
        if operation=="recent":
            from .garmin_individual_preferences import due,mark_queued
            if not due(root,key,u):raise Busy("Sincronización periódica no pendiente.")
        j={"binding":vault.binding(u),"operation":operation,"status":"queued",
           "submitted":stamp(),"updated":stamp(),"generation":row["generation"] if row else None,
           "candidate":candidate,"counts":{k:0 for k in COUNTS},"same_account_confirmed":same_account_confirmed}
        write_job(root,key,u.pk,j)
        if operation=="recent":mark_queued(root,key,u)
        return public_job(j)


def disconnect(user,*,explicit_confirmation=False):
    if explicit_confirmation is not True:raise vault.CredentialError("Confirma la desconexión.")
    u=vault.owner(user)
    root,key=vault.storage(allow_disabled=True)
    request_cancellation(root,u)
    with lock(root,f"{u.pk}.lock",blocking=False) as free:
        if not free:
            return {"status":"disconnect_pending","live_credential_removed":False,
                    "backups_erased":False,"provider_key_revoked":False}
        u=vault.owner(u)
        result=settle_cancellation(root,key,u)
        return result if result is not None else vault.safe_status(vault.own_row(root,key,u))


class BoundedClient:
    def __init__(self,client,guard):
        self.client,self.guard=client,guard
        self.downloads=0
    def _get(self,*args,**kwargs):
        self.guard()
        result=self.client._get(*args,**kwargs)
        self.guard()
        return result
    def search(self,*args,**kwargs):
        self.guard()
        result=self.client.search(*args,**kwargs)
        self.guard()
        return result
    def download(self,*args,**kwargs):
        self.guard()
        if self.downloads>=DOWNLOADS_PER_TURN:raise YieldBatch()
        self.downloads+=1
        result=self.client.download(*args,**kwargs)
        self.guard()
        return result


def run_one(root,key,uid):
    with lock(root,f"{uid}.lock",blocking=False) as free:
        if not free:return "busy"
        u=get_user_model().objects.filter(pk=uid,is_active=True,is_superuser=False).first()
        if u is not None and cancellation_pending(root,u):
            settle_cancellation(root,key,u)
            return "cancelled"
        j=read_job(root,key,uid)
        if not j:return "idle"
        if j["status"]=="running":
            finish(root,key,uid,j,"partial")
            return "partial"
        if j["status"]!="queued":return "idle"
        if (u is None or u.username.lower()=="demo" or j["binding"]!=vault.binding(u)
            or not queue_fresh(j)):
            finish(root,key,uid,j,"cancelled")
            return "cancelled"
        if j.get("retry_at") and timezone.now()<parse_datetime(j["retry_at"]):return "waiting"
        candidate=j["candidate"]
        j=finish(root,key,uid,j,"running") # discard pending key from disk before provider call
        counts={}
        prior={k:j.get("prior_"+k,0) for k in ("imported","linked")}
        def cumulative(values):
            return {k:values.get(k,0)+prior.get(k,0) for k in COUNTS}
        transient=None
        try:
            if cancellation_pending(root,u):raise Cancelled()
            row=vault.own_row(root,key,u)
            if (row["generation"] if row else None)!=j["generation"]:
                raise vault.CredentialError("Conexión modificada.")
            if j["operation"]=="connect":
                result=vault.connect_locked(root,key,u,candidate,same_account_confirmed=j["same_account_confirmed"])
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
                    if cancellation_pending(root,u):raise Cancelled()
                    if j["operation"]=="recent":
                        from .garmin_individual_preferences import active
                        d=active(root,key,u)
                        if not d or not d["periodic"]:raise Cancelled()
                    if time.monotonic()>=deadline:raise YieldBatch()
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
                    counts=values
                    guard()
                    if sum(counts.values())%5==0:
                        j=finish(root,key,uid,j,"running",cumulative(counts))
                bounded=BoundedClient(client,guard)
                from .garmin_wellness import sync_recovery
                cfg={"username":u.username,"api_key":row["api_key"],"individual_generation":row["generation"]}
                try:sync_recovery(bounded,u,cfg)
                except Exception:pass # separate health status; no secret or health logs
                guard()
                from .garmin_individual_preferences import capture_hook
                series_unavailable=False
                try:hook=capture_hook(root,key,u)
                except (OSError,ValueError,vault.CredentialError):
                    hook=None;series_unavailable=True
                from .garmin_incremental import recent_days,mark
                today=timezone.localdate()
                days,gap=(recent_days(root,key,u,row["generation"],today) if j["operation"]=="recent" else (None,False))
                counts=sync(bounded,u,days=days,max_pages=50,
                            on_progress=progress,progress_every=1,series_capture=hook)
                state="partial" if gap or counts.get("skipped") or counts.get("series_failed") or series_unavailable else "completed"
                if state=="completed":
                    mark(root,key,u,row["generation"],today)
            if state not in TERMINAL:state="unavailable"
        except YieldBatch:
            state="queued" if counts.get("imported",0)+counts.get("linked",0)>0 and not counts.get("skipped") and not counts.get("series_failed") else "partial"
        except Cancelled:
            state="cancelled"
        except (GarminTransientError,GarminHTTPError) as exc:
            if j["operation"] in SYNC_OPS and (isinstance(exc,GarminTransientError) or exc.code in (408,429,500,502,503,504)):
                transient=exc
            state="partial" if j["operation"] in SYNC_OPS else "unavailable"
        except (vault.CredentialError,GarminError):
            state="partial" if j["operation"] in SYNC_OPS else "unavailable"
        except Exception:
            # Do not expose provider exceptions or any arguments in job status.
            state="partial" if j["operation"] in SYNC_OPS else "unavailable"
        if cancellation_pending(root,u):
            settle_cancellation(root,key,u)
            return "cancelled"
        retry=False
        if transient is not None and j["attempts"]<len(RETRY_DELAYS):
            wait=max(RETRY_DELAYS[j["attempts"]],getattr(transient,"retry_after",None) or 0)
            due=timezone.now()+timedelta(seconds=wait)
            if due<parse_datetime(j["submitted"])+SYNC_QUEUE_TTL:
                j={**j,"attempts":j["attempts"]+1,"retry_at":due.isoformat()}
                state="queued";retry=True
        if state=="queued":
            # Round-robin continuation: restart enumeration, skip already imported
            # IDs using DB deduplication rather than trusting a mutable offset.
            if not retry:j={**j,"submitted":stamp(),"retry_at":None}
            j={**j,**{"prior_"+k:prior[k]+counts.get(k,0) for k in prior}}
        finish(root,key,uid,j,state,cumulative(counts))
        return state


def run_pending(max_jobs=20):
    if type(max_jobs) is not int or not 1<=max_jobs<=20:raise ValueError("Invalid job limit.")
    root,key=vault.storage()
    totals={}
    with lock(root,"individual-worker.lock",blocking=False) as free:
        if not free:return {"busy":1}
        entries=[]
        cancellations=[]
        for p in root.iterdir():
            match=CANCEL_NAME.fullmatch(p.name)
            if match:
                uid=int(match.group(1))
                u=get_user_model().objects.filter(pk=uid,is_active=True,is_superuser=False).first()
                try:
                    if u is not None and u.username.lower()!="demo" and cancellation_pending(root,u):
                        cancellations.append(uid)
                except vault.CredentialError:
                    totals["unavailable"]=totals.get("unavailable",0)+1
        for uid in sorted(cancellations)[:max_jobs]:
            try:state=run_one(root,key,uid)
            except (vault.CredentialError,OSError,ValueError):state="unavailable"
            totals[state]=totals.get(state,0)+1
        for p in root.iterdir():
            match=JOB_NAME.fullmatch(p.name)
            if not match:continue
            uid=int(match.group(1))
            if uid in cancellations:continue
            try:
                j=read_job(root,key,uid)
                if j and j["status"] in PENDING:
                    if j.get("retry_at") and queue_fresh(j) and timezone.now()<parse_datetime(j["retry_at"]):continue
                    entries.append((j["submitted"],uid))
            except vault.CredentialError:
                totals["unavailable"]=totals.get("unavailable",0)+1
        for _,uid in sorted(entries)[:max(0,max_jobs-len(cancellations))]:
            try:state=run_one(root,key,uid)
            except (vault.CredentialError,OSError,ValueError):state="unavailable"
            totals[state]=totals.get(state,0)+1
    return totals


def enqueue_due():
    """Only generation-bound, separately opted-in accounts; no network here."""
    from .garmin_individual_preferences import due
    root,key=vault.storage()
    totals={"periodic_queued":0,"periodic_unavailable":0}
    for p in root.iterdir():
        if not vault.FILE.fullmatch(p.name):continue
        u=get_user_model().objects.filter(pk=int(p.stem),is_active=True,is_superuser=False).first()
        if u is None or u.username.lower()=="demo":continue
        try:
            if not due(root,key,u):continue
            before=own_job(root,key,u)
            if before and before["status"] in PENDING:continue
            queued=enqueue(u,"recent")
            if queued["status"]=="queued":totals["periodic_queued"]+=1
        except Busy:continue
        except (vault.CredentialError,ValueError,OSError):totals["periodic_unavailable"]+=1
    return totals
