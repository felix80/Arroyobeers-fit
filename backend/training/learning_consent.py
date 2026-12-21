"""Private, explicitly scoped prospective capture gateway, no HTTP or scheduler.

Separate filesystem authorization/key/head and Django consent row; loss or
rollback of either blocks use. The trusted caller authenticates the owner.
"""
from contextlib import contextmanager
import hmac
import json
import os
from pathlib import Path
import re
import tempfile
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from cycling_engine import InputError
from cycling_prospective import ObservationArchive, PredictionLedger
from .garmin_queue import lock
from .maintenance import private_dir, private_file
from .models import ScientificLearningConsent
from .learning_capture import capture_reviewed_load, capture_recovery_candidates

SCOPE="prospective-observations-v1"
HEX=re.compile(r"[0-9a-f]{64}")
ZERO={"sequence":0,"digest":"0"*64}
EMPTY={"observation":dict(ZERO),"forecast":dict(ZERO)}


def roots(*,allow_disabled=False):
    if settings.DEBUG or (not allow_disabled and not settings.SCIENTIFIC_LEARNING_ENABLED):
        raise InputError("learning capture disabled")
    a,b=settings.SCIENTIFIC_LEARNING_ARCHIVE_ROOT,settings.SCIENTIFIC_LEARNING_ANCHOR_ROOT
    if not a or not b:
        raise InputError("separate configured storage required")
    x,y=Path(a),Path(b)
    if not x.is_absolute() or not y.is_absolute():
        raise InputError("absolute storage roots required")
    x,y=private_dir(x).resolve(),private_dir(y).resolve()
    if x==y or x in y.parents or y in x.parents:
        raise InputError("independent archive and anchor directories required")
    return x,y


def owner(user):
    if type(user.pk) is not int or user.pk<=0:
        raise InputError("invalid owner")
    u=get_user_model().objects.filter(pk=user.pk,is_active=True,is_superuser=False).first()
    if u is None or u.username.lower()=="demo" or u.username!=user.username:
        raise InputError("owner not available")
    return u


def state_path(anchor,uid):
    return anchor/(str(uid)+".json")


def read_state(anchor,uid):
    path=state_path(anchor,uid)
    try:
        private_file(path)
    except FileNotFoundError:
        return None
    if path.stat().st_size>4096:
        raise InputError("invalid authorization state")
    try:
        s=json.loads(path.read_text())
        if set(s)!={"generation","scope","key","head"} or s["scope"]!=SCOPE or not HEX.fullmatch(s["generation"]) or not HEX.fullmatch(s["key"]):
            raise ValueError()
        if set(s["head"])!=set(EMPTY):
            raise ValueError()
        for v in s["head"].values():
            if set(v)!=set(ZERO) or type(v["sequence"]) is not int or v["sequence"]<0 or not HEX.fullmatch(v["digest"]):
                raise ValueError()
        return s
    except (ValueError,TypeError,KeyError):
        raise InputError("invalid authorization state") from None


def fsync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def write_state(anchor,uid,s):
    fd,tmp=tempfile.mkstemp(prefix=".learning-",dir=anchor)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(s,f,separators=(",",":"),allow_nan=False)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,state_path(anchor,uid))
        fsync_dir(anchor)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def match(row,s):
    return (row is not None and s is not None and row.scope==SCOPE
            and hmac.compare_digest(row.generation,s["generation"]))


def grant(user,*,explicit_consent=False):
    if explicit_consent is not True:
        raise InputError("separate prospective consent required")
    u=owner(user)
    _,anchor=roots()
    with lock(anchor,f"{u.pk}.lock"):
        u=owner(u)
        row=ScientificLearningConsent.objects.filter(user=u).first()
        s=read_state(anchor,u.pk)
        if row is not None or s is not None:
            if not match(row,s):
                raise InputError("inconsistent authorization; revoke before granting")
            return {"status":"already_authorized","automatic_training_decision":False}
        generation=os.urandom(32).hex()
        with transaction.atomic():
            ScientificLearningConsent.objects.create(user=u,generation=generation,scope=SCOPE)
        write_state(anchor,u.pk,{"generation":generation,"scope":SCOPE,"key":os.urandom(32).hex(),"head":EMPTY})
        return {"status":"authorized_capture_only","automatic_training_decision":False}


def revoke(user,*,explicit_confirmation=False):
    if explicit_confirmation is not True:
        raise InputError("explicit revocation required")
    # Revocation must remain possible when feature is disabled, if roots remain configured.
    u=owner(user)
    _,anchor=roots(allow_disabled=True)
    with lock(anchor,f"{u.pk}.lock"):
        u=owner(u)
        path=state_path(anchor,u.pk)
        # Remove authorization/key before the database row. Do not follow symlinks.
        path.unlink(missing_ok=True)
        fsync_dir(anchor)
        ScientificLearningConsent.objects.filter(user=u).delete()
    return {"status":"revoked","live_key_removed":True,
            "encrypted_files_or_backups_erased":False,"automatic_training_decision":False}


@contextmanager
def authorized_archive(user):
    root,anchor=roots()
    u=owner(user)
    with lock(anchor,f"{u.pk}.lock"):
        u=owner(u)
        row=ScientificLearningConsent.objects.filter(user=u).first()
        s=read_state(anchor,u.pk)
        if not match(row,s):
            raise InputError("current consent or external authorization missing")
        path=private_dir(root/str(u.pk))/s["generation"]
        if not (path/"prospective.sqlite3").exists() and s["head"]!=EMPTY:
            raise InputError("archive missing; supervised recovery required")
        private_dir(path)
        # Private root and generation directories checked; no path supplied by client.
        with ObservationArchive(path,bytes.fromhex(s["key"]),u.pk,settings.TIME_ZONE) as a:
            l=PredictionLedger(a)
            if l.anchor(u.pk,consented=True)!=s["head"]:
                raise InputError("anchor/head mismatch; supervised recovery required")
            obs,_=a.scan();pred,_=l._scan()
            from cycling_prospective.archive import utc_now,parse_stamp
            stamps=([obs[-1][0]] if obs else [])+([parse_stamp(pred[-1]["captured_at"])] if pred else [])
            if stamps and utc_now()<max(stamps):
                raise InputError("archive clock rollback")
            yield u,a
            # A crash before this write fails closed next use, never auto-reconciles.
            s["head"]=l.anchor(u.pk,consented=True)
            write_state(anchor,u.pk,s)


def record_load(user,day,*,status,value,context,calendar_reviewed=False):
    with authorized_archive(user) as (u,a):
        r=capture_reviewed_load(u,a,day,status=status,value=value,context=context,
                                calendar_reviewed=calendar_reviewed,consented=True)
        return {"status":"captured","added":r["added"],"unchanged":r["unchanged"],
                "automatic_training_decision":False,"private_values_exported":False}


def record_recovery(user,*,contexts):
    with authorized_archive(user) as (u,a):
        return capture_recovery_candidates(u,a,contexts=contexts,consented=True)


def capture_status(user):
    with authorized_archive(user) as (u,a):
        rows,_=a.scan()
        latest={(r["kind"],r["metric"],r["date"]):r for _,r in rows}
        return {"status":"authorized_capture_only","revision_events":len(rows),
                "reviewed_load_days":sum(r["kind"]=="load" and r["reviewed"] and r["status"]!="unknown" for r in latest.values()),
                "unreviewed_outcome_candidates":sum(r["kind"]=="outcome" and not r["reviewed"] for r in latest.values()),
                "automatic_training_decision":False,"private_values_exported":False}
