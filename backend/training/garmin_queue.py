"""Single-owner, persistent request/status files. No credentials in the queue."""
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone
import fcntl
import json
import os
import tempfile
from .maintenance import private_dir, private_file

ROOT = Path.home() / ".config" / "arroyobeers-fit"
COUNTS = ("imported", "linked", "existing", "skipped")


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def lock(root, name, blocking=True):
    root = private_dir(root)
    fd = os.open(root / name, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        private_file(root / name)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


class GarminQueue:
    def __init__(self, root=None):
        self.root = private_dir(root if root is not None else ROOT)
        self.state = self.root / "garmin-full-status.json"
        self.marker = self.root / "garmin-full-request.json"

    def read(self, path):
        if not path.exists():
            return {}
        with private_file(path).open() as f:
            return json.load(f)

    def write(self, path, value):
        fd, tmp = tempfile.mkstemp(prefix=".garmin-full-", dir=self.root)
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(value, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def status(self, user_id):
        state = self.read(self.state)
        if state.get("owner") != user_id:
            return {"status": "idle"}
        if state["status"] == "running":
            with lock(self.root, ".garmin-sync.lock", blocking=False) as free:
                if free:
                    state = {**state, "status": "partial", "message": "Sincronización interrumpida. Pulsa Actualizar para continuar."}
        if state["status"] == "queued" and not self.marker.exists():
            # Read again in case the worker claimed the request during this check.
            newer = self.read(self.state)
            if newer.get("status") != "queued":
                state = newer
            elif not self.marker.exists():
                state = {**state,"status":"partial","message":"Solicitud interrumpida. Pulsa Actualizar."}
        return {k: v for k, v in state.items() if k != "owner"}

    def enqueue(self, user_id):
        with lock(self.root, ".garmin-queue.lock"):
            previous = self.status(user_id)
            if previous["status"] in ("queued", "running"):
                return previous
            state = {"owner": user_id, "status": "queued", "updated": now(),
                     "counts": {key: 0 for key in COUNTS}}
            self.write(self.state, state)
            self.write(self.marker, {"owner": user_id})
            return {k: v for k, v in state.items() if k != "owner"}

    def claim(self, user_id):
        # Caller holds the sync lock throughout the import.
        with lock(self.root, ".garmin-queue.lock"):
            pending = self.read(self.marker)
            if not pending:
                return False
            if pending.get("owner") != user_id:
                self.marker.unlink(missing_ok=True)
                return False
            self.update(user_id, "running", {})
            self.marker.unlink(missing_ok=True)
            return True

    def fail_pending(self):
        with lock(self.root, ".garmin-queue.lock"):
            pending=self.read(self.marker)
            if pending:
                self.update(pending["owner"],"partial",{},"No se pudo iniciar la sincronización. Consulta al administrador.")
                self.marker.unlink(missing_ok=True)

    def update(self, user_id, status, counts=None, message=None):
        value = {"owner": user_id, "status": status, "updated": now(),
                 "counts": {k: (counts or {}).get(k, 0) for k in COUNTS}}
        if message:
            value["message"] = message
        self.write(self.state, value)
