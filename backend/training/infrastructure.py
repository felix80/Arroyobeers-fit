"""Private operational report and non-destructive restoration rehearsal."""
from contextlib import closing
from datetime import datetime, timezone as utc_timezone
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import time

from django.conf import settings
from django.db import DatabaseError
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import garmin_individual as jobs, garmin_credentials as vault
from .maintenance import (readonly, snapshot, verify_db, check_schema,
                          backup_dir, retained_backups)
from .management.commands.ops_report import meminfo, number, service_state


def queue_snapshot(root,key):
    ids=set()
    for path in root.iterdir():
        match=jobs.JOB_NAME.fullmatch(path.name) or jobs.CANCEL_NAME.fullmatch(path.name)
        if match:ids.add(int(match.group(1)))
    owners=jobs.active_owners(ids)
    counts={k:0 for k in ("queued","deferred","running","expired","terminal","cancel_pending","invalid","orphaned")}
    counts["orphaned"]=len(ids)-len(owners)
    for user in owners.values():
        try:
            if jobs.cancellation_pending(root,user):
                counts["cancel_pending"]+=1
                continue
            row=jobs.own_job(root,key,user)
            if not row:continue
            state=row["status"]
            if state=="running":counts["running"]+=1
            elif state=="queued":
                if not jobs.queue_fresh(row):counts["expired"]+=1
                elif row.get("retry_at") and timezone.now()<parse_datetime(row["retry_at"]):counts["deferred"]+=1
                else:counts["queued"]+=1
            else:counts["terminal"]+=1
        except (vault.CredentialError,OSError,ValueError,TypeError):
            counts["invalid"]+=1
    return counts


def garmin_queue_report():
    """Distinguish unavailable states without exposing paths, keys or accounts."""
    enabled=bool(settings.GARMIN_INDIVIDUAL_ENABLED)
    result={"available":False,"enabled_in_this_process":enabled}
    if not enabled:
        return {**result,"diagnostic_state":"disabled"}
    try:
        root,key=vault.storage()
    except (vault.CredentialError,OSError,ValueError):
        return {**result,"diagnostic_state":"storage_unavailable"}
    try:
        counts=queue_snapshot(root,key)
    except (vault.CredentialError,OSError,ValueError,TypeError,DatabaseError):
        return {**result,"diagnostic_state":"queue_read_failed"}
    return {**result,"available":True,"diagnostic_state":"ready","counts":counts}


def rehearsal(source,expected):
    """Use a disposable copy, never replace the production file or retain an extra backup."""
    start=time.monotonic()
    with TemporaryDirectory(prefix="arroyobeers-rehearsal-",dir=source.parent) as tmp:
        copy=snapshot(source,Path(tmp),prefix="rehearsal",revoke_sessions=True)
        with closing(readonly(copy)) as db:
            verify_db(db)
            check_schema(db,expected,exact=True)
            for table in ("authtoken_token","django_session"):
                if db.execute("SELECT 1 FROM "+table+" LIMIT 1").fetchone():
                    raise ValueError("Session revocation failed.")
    return {"verified":True,"schema_exact":True,"sessions_removed_in_temporary_copy":True,
            "temporary_copy_removed":not Path(tmp).exists(),"seconds":round(time.monotonic()-start,3)}


def storage_report(path):
    with closing(readonly(path)) as db:
        page_size=db.execute("PRAGMA page_size").fetchone()[0]
        pages=db.execute("PRAGMA page_count").fetchone()[0]
        free=db.execute("PRAGMA freelist_count").fetchone()[0]
        indexes={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    return {"sqlite_file_bytes":path.stat().st_size,"allocated_page_bytes":pages*page_size,
            "reusable_page_bytes":free*page_size,
            "activity_calendar_index": "activity_user_date_id_idx" in indexes,
            "workout_calendar_index": "workout_user_date_id_idx" in indexes}


def report(expected,verify_restore=False):
    mem=meminfo()
    temp=number("/sys/class/thermal/thermal_zone0/temp")
    disk=shutil.disk_usage(settings.BASE_DIR)
    path=Path(settings.DATABASES["default"]["NAME"])
    result={"scope":"local aggregate; no account identifiers, credentials or sporting values",
            "ram_total_mib":mem.get("MemTotal"),"ram_available_mib":mem.get("MemAvailable"),
            "temperature_c":round(temp/1000,1) if temp is not None else None,
            "disk_free_bytes":disk.free,"disk_total_bytes":disk.total,
            "storage":storage_report(path),
            "units":{unit:service_state(unit) for unit in (
                "arroyobeers-api.service","caddy.service","arroyobeers-garmin-individual.timer",
                "arroyobeers-garmin-individual.service","arroyobeers-backup.timer","arroyobeers-backup.service")},
            "production_database_modified":False,"network_requested":False}
    result["garmin_queue"]=garmin_queue_report()
    directory=backup_dir()
    result["backup"]={"available":False}
    if directory.exists():
        try:
            files=retained_backups(directory)
            if files:
                stat=files[0].stat()
                age=max(0,datetime.now(utc_timezone.utc).timestamp()-stat.st_mtime)
                result["backup"]={"available":True,"retained":len(files),"latest_age_hours":round(age/3600,2),
                                  "latest_bytes":stat.st_size}
                if verify_restore:
                    try:result["backup"]["rehearsal"]=rehearsal(files[0],expected)
                    except (OSError,ValueError,sqlite3.Error):
                        result["backup"]["rehearsal"]={"verified":False}
        except (OSError,ValueError):
            pass
    return result
