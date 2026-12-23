"""Private generation-bound watermark of completed enumeration, not a calendar proof."""
from datetime import date,timedelta
import hmac
import json
import os
import tempfile
from django.utils import timezone
from . import garmin_credentials as vault
from .garmin_individual_preferences import signature
from .maintenance import private_file

OVERLAP_DAYS=14
MAX_DAYS=365

def path(root,u):
    return root/f"{u.pk}.syncwatermark"

def read(root,key,u,generation):
    p=path(root,u)
    try:
        private_file(p)
        if p.stat().st_nlink!=1 or p.stat().st_size>2048:raise ValueError()
        record=json.loads(p.read_text())
        d=record["data"]
        # Domain-separated signed shape; no credentials or provider IDs.
        if set(record)!={"data","mac"} or set(d)!={"kind","binding","generation","day"} or d["kind"]!="sync-watermark-v1" or not hmac.compare_digest(record["mac"],signature(key,d)) or d["binding"]!=vault.binding(u) or not vault.GEN.fullmatch(d["generation"]):raise ValueError()
        day=date.fromisoformat(d["day"])
        if day>timezone.localdate():raise ValueError()
        return day if d["generation"]==generation else None
    except FileNotFoundError:
        if not p.is_symlink():return None
        raise vault.CredentialError("Marcador de sincronización incoherente.") from None
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        raise vault.CredentialError("Marcador de sincronización incoherente.") from None

def recent_days(root,key,u,generation,today):
    prior=read(root,key,u,generation)
    days=OVERLAP_DAYS if prior is None else OVERLAP_DAYS+(today-prior).days
    return min(MAX_DAYS,days),days>MAX_DAYS

def mark(root,key,u,generation,day):
    if not vault.GEN.fullmatch(generation) or day>timezone.localdate():raise ValueError()
    body={"kind":"sync-watermark-v1","binding":vault.binding(u),"generation":generation,"day":day.isoformat()}
    fd,tmp=tempfile.mkstemp(prefix=".syncwatermark-",dir=root)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump({"data":body,"mac":signature(key,body)},f);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path(root,u));vault.fsync_dir(root)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
