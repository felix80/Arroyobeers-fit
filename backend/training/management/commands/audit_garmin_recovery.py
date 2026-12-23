"""Owner-authorized real recovery schema diagnostic, read-only and aggregate."""
import json
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from garmin_recovery.wellness import PersonalHealthAdapter
from training.garmin_personal import PersonalAPI, load_config
from training.garmin_queue import GarminQueue, lock
from training.recovery_audit import audit_recovery


class Command(BaseCommand):
    help = "Comprueba sueño, VFC y FC reposo de 28 días cerrados sin guardar valores."

    def add_arguments(self, parser):
        parser.add_argument("--consent-own-account", action="store_true")
        parser.add_argument("--as-of", required=True)

    def handle(self, *args, **options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento explícito de recuperación propia.")
        try:
            day = date.fromisoformat(options["as_of"])
            if day > timezone.localdate() or day.toordinal() <= 28:
                raise ValueError("invalid date")
            queue = GarminQueue()
            with lock(queue.root, ".garmin-sync.lock", blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg = load_config()
                user = get_user_model().objects.get(username=cfg["username"], is_active=True, is_superuser=False)
                if user.username.lower()=="demo":
                    raise CommandError("Cuenta no admisible.")
                client = PersonalAPI(cfg["api_key"])
                client.authenticate()
                self.stderr.write("Autenticación correcta. Consultando recuperación únicamente en memoria.")
                report = audit_recovery(PersonalHealthAdapter(client), user.pk, day, consented=True)
                self.stdout.write(json.dumps(report, indent=2, allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Auditoría de recuperación no completada; no se muestran datos privados.") from None
