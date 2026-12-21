"""Read-only local power windows by prior observed core work."""
import json
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.activity_series import prepare_key
from training.archived_durability import audit_durability
from training.garmin_personal import load_config
from training.garmin_queue import GarminQueue, lock


class Command(BaseCommand):
    help = "Ventanas de potencia por trabajo observado previo; sin validar durabilidad."

    def add_arguments(self, parser):
        parser.add_argument("--consent-own-account", action="store_true")
        parser.add_argument("--as-of", required=True)
        parser.add_argument("--include-power-values", action="store_true")
        parser.add_argument("--include-review-dates", action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento de la cuenta propia.")
        try:
            day = date.fromisoformat(options["as_of"])
            if day>timezone.localdate() or day.toordinal()<=90:
                raise ValueError("invalid date")
            queue = GarminQueue()
            with lock(queue.root,".garmin-sync.lock",blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg = load_config()
                user = get_user_model().objects.get(username=cfg["username"],is_active=True,is_superuser=False)
                if user.username.lower()=="demo":
                    raise ValueError("invalid account")
                report = audit_durability(user,prepare_key(user.pk),day,include_values=options["include_power_values"],include_review_dates=options["include_review_dates"])
                self.stdout.write(json.dumps(report,indent=2,allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Auditoría de durabilidad no completada; no se muestran datos privados.") from None
