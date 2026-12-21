"""Read-only, owner-scoped descriptive historical load."""
import json
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from cycling_engine.metrics import number
from training.activity_series import prepare_key
from training.archived_load import audit_load
from training.garmin_personal import load_config
from training.garmin_queue import GarminQueue, lock


class Command(BaseCommand):
    help = "Resumen histórico de series locales cualificadas, referencias hipotéticas y cobertura."

    def add_arguments(self, parser):
        parser.add_argument("--consent-own-account", action="store_true")
        parser.add_argument("--as-of", required=True)
        parser.add_argument("--ftp-reference", type=float, required=True)
        parser.add_argument("--hrmax-reference", type=float, required=True)

    def handle(self, *args, **options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento de la cuenta propia.")
        try:
            day = date.fromisoformat(options["as_of"])
            if day > timezone.localdate() or day.toordinal() <= 90:
                raise ValueError("invalid date")
            ftp = number(options["ftp_reference"], "FTP reference", minimum=1, maximum=3000)
            hr = number(options["hrmax_reference"], "HRmax reference", minimum=1, maximum=300)
            queue = GarminQueue()
            with lock(queue.root, ".garmin-sync.lock", blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg = load_config()
                user = get_user_model().objects.get(username=cfg["username"], is_active=True, is_superuser=False)
                if user.username.lower() == "demo":
                    raise CommandError("Cuenta no admisible.")
                report = audit_load(user, prepare_key(user.pk), day, ftp, hr)
                self.stdout.write(json.dumps(report, indent=2, allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Auditoría no completada; no se muestran datos privados.") from None
