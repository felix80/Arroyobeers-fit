"""Read-only learning integration and readiness check."""
import json
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.garmin_personal import load_config
from training.garmin_queue import GarminQueue, lock
from training.learning_audit import audit_learning


class Command(BaseCommand):
    help="Audita requisitos del modelo individual y controles sintéticos; no ajusta datos reales."

    def add_arguments(self,parser):
        parser.add_argument("--consent-own-account",action="store_true")
        parser.add_argument("--as-of",required=True)

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento de la cuenta propia.")
        try:
            day=date.fromisoformat(options["as_of"])
            if day>timezone.localdate() or day.toordinal()<=365:
                raise ValueError("invalid date")
            queue=GarminQueue()
            with lock(queue.root,".garmin-sync.lock",blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg=load_config()
                user=get_user_model().objects.get(username=cfg["username"],is_active=True,is_superuser=False)
                if user.username.lower()=="demo":
                    raise ValueError("invalid account")
                report=audit_learning(user,day)
                self.stdout.write(json.dumps(report,indent=2,allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Auditoría de aprendizaje no completada; no se muestran datos privados.") from None
