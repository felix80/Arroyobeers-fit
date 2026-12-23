"""Compute a reviewed local ratio, without a verified-calendar assertion."""
import json
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.activity_series import prepare_key
from training.archived_field_review import review_window
from training.garmin_personal import load_config
from training.garmin_queue import GarminQueue, lock


class Command(BaseCommand):
    help="Calcula el cociente descriptivo potencia/pulso en una ventana revisada."

    def add_arguments(self,parser):
        parser.add_argument("--consent-own-account",action="store_true")
        parser.add_argument("--review-date",required=True)
        parser.add_argument("--session-offset-s",type=int,required=True)
        parser.add_argument("--power-candidate",required=True)
        parser.add_argument("--hr-candidate",required=True)
        parser.add_argument("--confirm-reviewed-setup-warmup-conditions",action="store_true")
        parser.add_argument("--include-aggregate-values",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"] or not options["confirm_reviewed_setup_warmup_conditions"]:
            raise CommandError("Requiere entorno privado y revisión expresa de la sesión por el titular.")
        try:
            day=date.fromisoformat(options["review_date"])
            if day>=timezone.localdate():
                raise ValueError("date not closed")
            queue=GarminQueue()
            with lock(queue.root,".garmin-sync.lock",blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg=load_config()
                user=get_user_model().objects.get(username=cfg["username"],is_active=True,is_superuser=False)
                if user.username.lower()=="demo":
                    raise ValueError("invalid account")
                report=review_window(user,prepare_key(user.pk),day,options["session_offset_s"],
                    options["power_candidate"],options["hr_candidate"],owner_reviewed=True,
                    include_values=options["include_aggregate_values"])
                self.stdout.write(json.dumps(report,indent=2,allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Ventana no verificable; no se muestran datos privados.") from None
