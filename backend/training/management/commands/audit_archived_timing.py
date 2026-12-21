"""Local read-only audit, no Garmin requests or row export."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from training.activity_series import prepare_key
from training.archived_timing import audit
from training.garmin_personal import load_config
from training.garmin_queue import GarminQueue, lock


class Command(BaseCommand):
    help = "Revisa temporización y cobertura de series archivadas sin reparar ni descargar FIT."

    def add_arguments(self, parser):
        parser.add_argument("--consent-own-account", action="store_true")

    def handle(self, *args, **options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento de la cuenta propia.")
        try:
            queue = GarminQueue()
            with lock(queue.root, ".garmin-sync.lock", blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg = load_config()
                user = get_user_model().objects.get(username=cfg["username"], is_active=True, is_superuser=False)
                if user.username.lower() == "demo":
                    raise CommandError("Cuenta no admisible.")
                report = audit(user, prepare_key(user.pk))
                self.stdout.write(json.dumps(report, indent=2, allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Auditoría no completada; no se muestran datos privados.") from None
