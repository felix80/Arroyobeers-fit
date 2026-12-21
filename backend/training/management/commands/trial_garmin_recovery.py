"""Run a real consent lifecycle in a disposable isolated DB/key/anchor."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.garmin_personal import PersonalAPI, load_config
from training.garmin_queue import GarminQueue, lock
from training.recovery_cycle import run_cycle


def binding(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(",",":")).encode()).hexdigest()


class Command(BaseCommand):
    help = "Ensayo aislado de persistencia y revocación de recuperación. No activa producción."

    def add_arguments(self, parser):
        parser.add_argument("--consent-own-account", action="store_true")
        parser.add_argument("--isolated-worker", action="store_true")
        parser.add_argument("--confirm-comparable-device-context", action="store_true")

    def handle(self, *args, **options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento de recuperación propia.")
        try:
            if options["isolated_worker"]:
                self.worker(options["confirm_comparable_device_context"])
                return
            if hasattr(settings, "RECOVERY_TRIAL_ROOT"):
                raise ValueError("nested trial")
            queue = GarminQueue()
            with lock(queue.root, ".garmin-sync.lock", blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg = load_config()
                real = get_user_model().objects.get(username=cfg["username"], is_active=True, is_superuser=False)
                if real.username.lower()=="demo" or real.username=="isolated-other-not-owner":
                    raise ValueError("invalid owner")
                with TemporaryDirectory(prefix="arroyobeers-recovery-trial-") as root:
                    env = os.environ.copy()
                    env.update(DJANGO_SETTINGS_MODULE="config.recovery_trial_settings",
                               ARROYOBEERS_RECOVERY_TRIAL_ROOT=str(Path(root).resolve()),
                               ARROYOBEERS_RECOVERY_TRIAL_BINDING=binding(cfg),
                               DJANGO_SECRET_KEY=os.urandom(48).hex(), DJANGO_DEBUG="0", DJANGO_PUBLIC_API="0")
                    env.pop("POSTGRES_HOST", None)
                    runner = [sys.executable, str(settings.BASE_DIR/"manage.py")]
                    common = {"cwd": settings.BASE_DIR, "env": env, "capture_output": True,
                              "text": True, "check": True, "timeout": 180, "umask": 0o077}
                    subprocess.run(runner+["migrate","--noinput"], **common)
                    flags = ["--confirm-comparable-device-context"] if options["confirm_comparable_device_context"] else []
                    result = subprocess.run(runner+["trial_garmin_recovery","--consent-own-account","--isolated-worker"]+flags, **common)
                    report = json.loads(result.stdout)
                report["isolated_directory_removed"] = not Path(root).exists()
                report["production_consent_modified"] = False
                self.stdout.write(json.dumps(report, indent=2, allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Ensayo no completado; no se muestran datos privados.") from None

    def worker(self, comparable_device_context_reviewed):
        root = getattr(settings, "RECOVERY_TRIAL_ROOT", None)
        if root is None or settings.DATABASES["default"]["NAME"] != root/"trial.sqlite3" or settings.GARMIN_RECOVERY_KEY_PATH != root/"trial-recovery.key":
            raise ValueError("worker requires dedicated trial settings")
        cfg = load_config()
        expected = os.getenv("ARROYOBEERS_RECOVERY_TRIAL_BINDING", "")
        if not hmac.compare_digest(binding(cfg), expected):
            raise ValueError("owner config changed")
        if get_user_model().objects.exists() or cfg["username"].lower()=="demo":
            raise ValueError("nonempty trial database")
        key = root/"trial-recovery.key"
        fd = os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(os.urandom(32))
            stream.flush()
            os.fsync(stream.fileno())
        user = get_user_model().objects.create_user(username=cfg["username"])
        def client_factory():
            client = PersonalAPI(cfg["api_key"])
            client.authenticate()
            return client
        report = run_cycle(client_factory, user, cfg, timezone.localdate(),
                           comparable_device_context_reviewed=comparable_device_context_reviewed)
        self.stdout.write(json.dumps(report, allow_nan=False))
