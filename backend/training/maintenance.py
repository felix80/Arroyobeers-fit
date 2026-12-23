"""Private local maintenance. No HTTP endpoints or external storage."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import sqlite3
import stat
import tempfile
import time
from contextlib import closing

BACKUP_NAME = re.compile(r"auto-\d{8}T\d{12}Z\.sqlite3")
RESULT_KEYS = ("imported", "linked", "existing", "skipped", "enriched", "hr_enriched")


def private_dir(path):
    path = Path(path)
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("El directorio debe pertenecer al usuario y tener permisos 0700.")
    return path


def private_file(path):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("El archivo debe ser regular, propio y privado (0600).")
    return path


def readonly(path):
    return sqlite3.connect(private_file(path).absolute().as_uri() + "?mode=ro", uri=True, timeout=15)


def verify_db(conn):
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite no supera la comprobación de integridad.")
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("SQLite contiene referencias incoherentes.")
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {"django_migrations", "auth_user", "training_activity", "authtoken_token", "django_session"}
    if not required <= tables:
        raise ValueError("No parece una base de datos de Arroyobeers-fit.")


def check_schema(conn,required_migrations,*,exact=False):
    applied=set(conn.execute("SELECT app,name FROM django_migrations"))
    expected=set(required_migrations)
    if not expected<=applied or (exact and applied!=expected):
        raise ValueError("La copia pertenece a otro esquema; requiere una revisión separada.")


def snapshot(source, directory, prefix="auto", revoke_sessions=False):
    """SQLite online snapshot, checked before publishing an atomic private copy."""
    directory = private_dir(directory)
    source = private_file(source)
    target = directory / (prefix + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".sqlite3")
    fd, temp = tempfile.mkstemp(prefix=".snapshot-", dir=directory)
    os.close(fd)
    try:
        with closing(readonly(source)) as src, closing(sqlite3.connect(temp, timeout=15)) as dst:
            deadline=time.monotonic()+300
            def progress(status,remaining,total):
                if time.monotonic()>deadline:
                    raise ValueError("Tiempo límite de copia agotado.")
            src.backup(dst, pages=256, sleep=0.1, progress=progress)
            verify_db(dst)
            if revoke_sessions:
                with dst:
                    dst.execute("DELETE FROM authtoken_token")
                    dst.execute("DELETE FROM django_session")
                verify_db(dst)
            # Ensure a portable single-file snapshot, even if the source uses WAL.
            if dst.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower() != "delete":
                raise ValueError("No se pudo cerrar el diario de la copia.")
        with open(temp, "rb") as file:
            os.fsync(file.fileno())
        os.replace(temp, target)
        dirfd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
        return target
    finally:
        for suffix in ("", "-journal", "-wal", "-shm"):
            try:
                os.unlink(temp + suffix)
            except FileNotFoundError:
                pass


def retained_backups(directory):
    directory = private_dir(directory)
    result = []
    for path in directory.iterdir():
        if BACKUP_NAME.fullmatch(path.name):
            # Foreign or non-private lookalikes must never be deleted.
            try:
                result.append(private_file(path))
            except (OSError, ValueError):
                continue
    return sorted(result, reverse=True)


def save_latest_backup(source, directory):
    """Serialize automatic snapshots and remove older ones only after success."""
    import fcntl
    directory = private_dir(directory)
    # The lock stays in place; concurrent console and timer runs share it.
    fd = os.open(directory / ".backup.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        private_file(directory / ".backup.lock")
        fcntl.flock(fd, fcntl.LOCK_EX)
        target = snapshot(source, directory)
        for path in retained_backups(directory):
            if path != target:
                path.unlink()
        dirfd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
        return target
    finally:
        os.close(fd)


def backup_dir():
    return Path.home() / "backups-arroyobeers" / "automatic"


def sync_status_path():
    return Path.home() / ".config" / "arroyobeers-fit" / "garmin-status.json"


def read_sync_events(path=None):
    path = path or sync_status_path()
    if not path.exists():
        return []
    with private_file(path).open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("Registro de sincronización inválido.")
    return data[-20:]


def record_sync_event(status, result=None, path=None):
    """Bounded diagnostic log; never accept raw exception messages or personal data."""
    if status not in {"started", "ok", "account_invalid", "garmin_error", "db_conflict", "unexpected", "interrupted"}:
        raise ValueError("Estado no válido.")
    path = path or sync_status_path()
    private_dir(path.parent)
    event = {"utc": datetime.now(timezone.utc).isoformat(), "status": status}
    if result is not None:
        event["counts"] = {k: v for k, v in result.items() if k in RESULT_KEYS and type(v) is int and v >= 0}
    history = read_sync_events(path)
    fd, temp = tempfile.mkstemp(prefix=".garmin-status-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump((history + [event])[-20:], file)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def restore_offline(prepared, live, required_migrations, *, exact_schema=False):
    """Only invoked after the local operator and service checks confirm downtime."""
    import shutil
    live = Path(live)
    prepared = private_file(prepared)
    if live.exists():
        private_file(live)
        if prepared.samefile(live):
            raise ValueError("La copia no puede ser la base activa.")
    for path in (live, prepared):
        for suffix in ("-wal", "-shm", "-journal"):
            if Path(str(path) + suffix).exists():
                raise ValueError("Hay un diario SQLite pendiente; no se sustituirá la base.")
    fd, temp = tempfile.mkstemp(prefix=".restore-", dir=live.parent)
    try:
        with os.fdopen(fd, "wb") as file, prepared.open("rb") as src:
            shutil.copyfileobj(src, file)
            file.flush()
            os.fsync(file.fileno())
        with closing(readonly(temp)) as conn:
            verify_db(conn)
            applied = set(conn.execute("SELECT app,name FROM django_migrations"))
            if not set(required_migrations) <= applied:
                raise ValueError("La copia pertenece a otro esquema; requiere migración separada.")
            for table in ("authtoken_token", "django_session"):
                if conn.execute("SELECT 1 FROM " + table + " LIMIT 1").fetchone():
                    raise ValueError("La copia todavía contiene sesiones activas.")
        # Keep a verified emergency snapshot before modifying the original.
        emergency = snapshot(live, prepared.parent, prefix="pre-restore") if live.exists() else None
        os.replace(temp, live)
        dirfd = os.open(live.parent, os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
        return emergency
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
