"""One-account Garmin wellness pilot. No live retrieval by HTTP handlers.

Encrypted minimal rolling snapshot; explicit separate consent and key binding.
No recovery prescription, clinical interpretation, or sensor comparability claim.
"""
from datetime import timedelta
import hashlib,hmac,json,os,tempfile
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cycling_engine import InputError
from garmin_recovery.wellness import PersonalHealthAdapter,fetch_recovery,review_trends
from .garmin_personal import CONFIG,load_config,GarminError
from .maintenance import private_dir,private_file
from .garmin_queue import lock
from .models import GarminRecoveryConsent

KEY_PATH=getattr(settings,"GARMIN_RECOVERY_KEY_PATH",CONFIG.parent/"garmin-recovery.key")
VERSION="garmin-wellness-app-v1"
STREAMS={"sleep":"sleep_seconds","hrv":"overnight_hrv_ms","daily":"resting_hr_bpm"}


def load_recovery_key():
    private_dir(KEY_PATH.parent)
    path=private_file(KEY_PATH)
    if path.stat().st_size!=32:raise InputError("Clave de cifrado no válida")
    key=path.read_bytes()
    if len(key)!=32:raise InputError("Clave de cifrado no válida")
    return key


def _allowed(user,cfg):
    return (settings.GARMIN_RECOVERY_ENABLED and not settings.DEBUG and user.is_active and not user.is_superuser
            and user.username.lower()!="demo" and cfg["username"]==user.username
            and bool(cfg.get("individual_generation"))==settings.GARMIN_INDIVIDUAL_ENABLED)


def _binding(user,cfg,key):
    parts=[VERSION,user.pk,user.username,cfg["api_key"]]
    if cfg.get("individual_generation"):parts.extend(["individual",cfg["individual_generation"]])
    return hmac.new(key,json.dumps(parts,separators=(",",":")).encode(),hashlib.sha256).hexdigest()


def _context(user):
    if not settings.GARMIN_RECOVERY_ENABLED or settings.DEBUG or not user.is_active or user.is_superuser or user.username.lower()=="demo":return None
    try:
        if settings.GARMIN_INDIVIDUAL_ENABLED:
            from .garmin_credentials import CredentialError,owner,storage,own_row
            from .garmin_individual import cancellation_pending
            try:
                u=owner(user);root,vkey=storage()
                row=own_row(root,vkey,u)
                if row is None or row["state"]=="rejected" or cancellation_pending(root,u):return None
                cfg={"username":u.username,"api_key":row["api_key"],"individual_generation":row["generation"]}
            except CredentialError:return None
        else:
            cfg=load_config()
        if not _allowed(user,cfg):return None
        key=load_recovery_key()
        return cfg,key,_binding(user,cfg,key)
    except (GarminError,InputError,OSError,ValueError,TypeError):
        return None


def _anchor_path(user):
    return KEY_PATH.parent / f"garmin-recovery-consent-{user.pk}.anchor"


def _anchor_lock(user):
    return lock(KEY_PATH.parent, f"garmin-recovery-consent-{user.pk}.lock")


def _anchor_digest(row,key):
    message=json.dumps(["consent-anchor-v1",row.user_id,row.generation,row.credential_binding],separators=(",",":")).encode()
    return hmac.new(key,message,hashlib.sha256).hexdigest()


def _anchor_matches(user,row,key):
    try:
        private_dir(KEY_PATH.parent)
        path=private_file(_anchor_path(user))
        if path.stat().st_size!=64:return False
        return hmac.compare_digest(path.read_text(encoding="ascii"),_anchor_digest(row,key))
    except (OSError,ValueError,TypeError):
        return False


def _fsync_directory(root):
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def _write_anchor(user,row,key):
    root=private_dir(KEY_PATH.parent)
    fd,tmp=tempfile.mkstemp(prefix=".recovery-consent-",dir=root)
    try:
        with os.fdopen(fd,"w",encoding="ascii") as f:
            f.write(_anchor_digest(row,key));f.flush();os.fsync(f.fileno())
        os.replace(tmp,_anchor_path(user))
        _fsync_directory(root)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def _remove_anchor(user):
    root=private_dir(KEY_PATH.parent)
    _anchor_path(user).unlink(missing_ok=True)
    _fsync_directory(root)


def remove_anchor_on_delete(sender,instance,**kwargs):
    # Cascade/admin deletion must also invalidate the external authorization.
    # No filesystem lock inside DB deletion: avoid lock-order inversion.
    path=KEY_PATH.parent / f"garmin-recovery-consent-{instance.user_id}.anchor"
    if path.exists() or path.is_symlink():
        root=private_dir(KEY_PATH.parent)
        path.unlink(missing_ok=True)
        _fsync_directory(root)


def _aad(row,as_of):
    return json.dumps([VERSION,row.user_id,row.generation,row.credential_binding,as_of],separators=(",",":")).encode()


def _encrypt(row,report,key,today):
    nonce=os.urandom(12)
    return nonce,AESGCM(key).encrypt(nonce,json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),_aad(row,today.isoformat()))


def _decrypt(row,key):
    if row.as_of is None or row.ciphertext is None or row.nonce is None:return None
    try:
        report=json.loads(AESGCM(key).decrypt(bytes(row.nonce),bytes(row.ciphertext),_aad(row,row.as_of.isoformat())))
        if report["as_of"]!=row.as_of.isoformat():raise ValueError()
        return report
    except Exception:raise InputError("Copia de recuperación no válida") from None


def _minimal(report,today):
    dates=[str(today-timedelta(days=i)) for i in range(28,0,-1)]
    if set(report["days"])!=set(dates):raise InputError("Ventana incompleta")
    out={"as_of":str(today),"days":{d:{} for d in dates},"sources":{},
         "not_live_validated_schema":True,"automatic_training_decision":False}
    for name,key in STREAMS.items():
        src=report["sources"][name]
        status=src["status"]
        if status not in ("parsed_candidate_schema","request_failed","schema_review_required"):raise InputError("Estado de fuente desconocido")
        out["sources"][name]={"status":status}
        for day in dates:
            r=report["days"][day].get(name)
            if status!="parsed_candidate_schema":
                if r is not None:raise InputError("Estado de fuente contradictorio")
                continue
            if r is None:raise InputError("Estado diario ausente")
            if r["status"] in ("missing","invalid_or_missing_fields"):
                out["days"][day][name]={"status":r["status"],"metrics":None}
                continue
            if r["status"]!="observed":raise InputError("Estado diario desconocido")
            metrics=r["metrics"]
            val=metrics.get(key)
            if val is None or (name=="sleep" and metrics.get("provider_window_confirmed") is False):
                out["days"][day][name]={"status":"invalid_or_missing_fields","metrics":None}
            else:
                out["days"][day][name]={"status":"observed","metrics":{key:val}}
                if name=="sleep":
                    out["days"][day][name]["metrics"]["provider_window_confirmed"]=metrics.get("provider_window_confirmed")
                if name=="hrv":
                    indicator=metrics.get("provider_status")
                    if isinstance(indicator,str) and indicator.lower() in ("balanced","unbalanced","low","poor","none","unknown"):
                        out["days"][day][name]["metrics"]["provider_status"]=indicator.lower()
    return out


def _basic(status,consented=False):
    return {"mode":"garmin_recovery","status":status,"consented":consented,
            "automatic_training_decision":False,"schema_validated":False,"comparable_device_context_reviewed":False}


def recovery_status(user,today):
    row=GarminRecoveryConsent.objects.filter(user=user).first()
    ctx=_context(user)
    if ctx is None:return _basic("unavailable",row is not None)
    if row is None:return _basic("consent_required")
    _,key,binding=ctx
    if not hmac.compare_digest(row.credential_binding,binding):return _basic("binding_changed",True)
    if not _anchor_matches(user,row,key):return _basic("consent_anchor_missing",True)
    if row.as_of is None:return _basic("waiting_sync",True)
    if row.as_of>today:return _basic("invalid_snapshot",True)
    try:report=_decrypt(row,key)
    except InputError:return _basic("invalid_snapshot",True)
    if report is None:return _basic("waiting_sync",True)
    # No comparison without a reviewed device/protocol context; never label
    # Garmin nightly HRV as independently calculated RMSSD.
    trends=review_trends(report,comparable_device_context_reviewed=False)
    days=sorted(report["days"])
    recent=[]
    counts={s:0 for s in STREAMS}
    for day in days:
        values={}
        for s,k in STREAMS.items():
            r=report["days"][day].get(s,{})
            values[k]=r["metrics"].get(k) if r.get("status")=="observed" else None
            if values[k] is not None:counts[s]+=1
        if day in days[-7:]:recent.append({"date":day,**values})
    sleep_windows={"confirmed":0,"not_reported":0,"unconfirmed":0}
    for day in days:
        value=report["days"][day].get("sleep",{})
        if value.get("status")=="observed":
            flag=value["metrics"].get("provider_window_confirmed")
            sleep_windows["confirmed" if flag is True else "unconfirmed" if flag is False else "not_reported"]+=1
    out=_basic("observations" if row.as_of==today else "stale_observations",True)
    out["sleep_window_coverage"]=sleep_windows
    out.update(as_of=str(row.as_of),start=days[0],end=days[-1],coverage=counts,recent=recent,
               sources={k:v["status"] for k,v in report["sources"].items()},
               descriptive={k:trends[k] for k in ("sleep_observed_nights","sleep_mean_hours","resting_hr_observed_days","resting_hr_mean_bpm",
                                                   "hrv_recent_sample_count","hrv_baseline_sample_count")},
               notice="Valores comunicados por Garmin; sin comparación fisiológica verificada ni decisión automática.")
    return out


def current_recovery_report(user,today):
    """Only exact current, authorized closed-window observations."""
    row=GarminRecoveryConsent.objects.filter(user=user,as_of=today).first()
    ctx=_context(user)
    if row is None or ctx is None:return None
    _,key,binding=ctx
    if not hmac.compare_digest(row.credential_binding,binding) or not _anchor_matches(user,row,key):return None
    try:return _decrypt(row,key)
    except InputError:return None


def grant_recovery(user,today,body):
    if set(body)!={"action","consent","own_account"} or body["consent"] is not True or body["own_account"] is not True:
        raise InputError("Consentimiento separado requerido")
    ctx=_context(user)
    if ctx is None:raise InputError("No hay vinculación personal y clave de recuperación")
    _,key,binding=ctx
    try:
        with _anchor_lock(user):
            with transaction.atomic():
                fresh=get_user_model().objects.select_for_update().get(pk=user.pk)
                new_ctx=_context(fresh)
                if new_ctx is None or not hmac.compare_digest(new_ctx[2],binding):
                    raise InputError("Vinculación modificada")
                row=GarminRecoveryConsent.objects.filter(user=user).first()
                if row is not None:
                    if not hmac.compare_digest(row.credential_binding,binding) or not _anchor_matches(user,row,key):
                        raise InputError("Revoca la vinculación anterior primero")
                    created=False
                else:
                    row=GarminRecoveryConsent.objects.create(user=user,credential_binding=binding,generation=os.urandom(32).hex())
                    created=True
            if created:_write_anchor(user,row,key)
    except (OSError,ValueError) as exc:
        if isinstance(exc,InputError):raise
        raise InputError("No se pudo guardar la autorización privada") from None
    return recovery_status(user,today)


def revoke_recovery(user,body):
    if set(body)!={"action","confirm"} or body["confirm"] is not True:raise InputError("Confirmación requerida")
    try:
        with _anchor_lock(user):
            # External anchor is removed durably BEFORE deleting the database row.
            # Restoring a database backup must never restore authorization.
            _remove_anchor(user)
            with transaction.atomic():
                get_user_model().objects.select_for_update().get(pk=user.pk)
                GarminRecoveryConsent.objects.filter(user=user).delete()
    except (OSError,ValueError):
        raise InputError("No se pudo revocar la autorización privada") from None
    return _basic("revoked")


def sync_recovery(client,user,cfg,today=None):
    """Called from existing serialized worker; no credentials in task queue.
    Recheck consent/binding after network I/O; no saved result after revocation.
    """
    today=today or timezone.localdate()
    if not _allowed(user,cfg):return "disabled"
    row=GarminRecoveryConsent.objects.filter(user=user).first()
    if row is None:return "not_consented"
    ctx=_context(user)
    if ctx is None:return "unavailable"
    _,key,binding=ctx
    if not hmac.compare_digest(binding,_binding(user,cfg,key)) or not hmac.compare_digest(row.credential_binding,binding):
        return "binding_changed"
    if not _anchor_matches(user,row,key):return "consent_anchor_missing"
    if row.as_of is not None and row.as_of>=today:return "already_current"
    generation=row.generation
    if settings.GARMIN_INDIVIDUAL_ENABLED:
        # Even if the provider adapter catches a failed request, do not issue
        # subsequent health requests without checking live authorization again.
        underlying=client
        class ConsentClient:
            def _get(self,path,limit):
                current=GarminRecoveryConsent.objects.filter(user=user,generation=generation).first()
                fresh=_context(user)
                if current is None or fresh is None or not hmac.compare_digest(fresh[2],binding) or not _anchor_matches(user,current,key):
                    raise InputError("Recovery authorization changed")
                return underlying._get(path,limit)
        client=ConsentClient()
    report=_minimal(fetch_recovery(PersonalHealthAdapter(client),user.pk,user.pk,str(today-timedelta(days=28)),
                                    str(today-timedelta(days=1)),str(today),consented=True),today)
    with _anchor_lock(user),transaction.atomic():
        current_user=get_user_model().objects.select_for_update().filter(pk=user.pk,is_active=True,is_superuser=False).first()
        current=GarminRecoveryConsent.objects.filter(user=user,generation=generation).first()
        if current_user is None or current is None:return "revoked_or_changed"
        new_ctx=_context(current_user)
        if new_ctx is None or not hmac.compare_digest(new_ctx[2],binding) or not hmac.compare_digest(current.credential_binding,binding):
            return "revoked_or_changed"
        if not _anchor_matches(user,current,key):return "revoked_or_changed"
        if current.as_of is not None and current.as_of>=today:return "already_current"
        if timezone.localdate()!=today:return "date_changed"
        nonce,ciphertext=_encrypt(current,report,key,today)
        current.as_of=today;current.nonce=nonce;current.ciphertext=ciphertext
        current.save(update_fields=["as_of","nonce","ciphertext"])
    return "collected"
