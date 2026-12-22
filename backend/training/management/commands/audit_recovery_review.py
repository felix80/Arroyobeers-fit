"""Owner-authorized local readiness audit without exporting values or changing consent."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from training.daily_review import daily_review


class Command(BaseCommand):
    help="Audita disponibilidad y protección de la revisión diaria; no consulta Garmin."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--consent-own-account",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True,is_superuser=False)
            if user.username.lower()=="demo":raise ValueError("demo")
            r=daily_review(user,timezone.localdate())
            result={"recovery_status":r["recovery"]["status"],
                    "garmin_coverage":r["recovery"]["coverage"],
                    "subjective_coverage":{k:v["coverage"] for k,v in r["subjective_history"].items()},
                    "planning_state":r["interruption"]["status"],
                    "training_decision":r["automatic_training_decision"],
                    "prescription_enabled":r["prescription_enabled"],
                    "candidate_available":r["candidate"] is not None,
                    "private_values_exported":False,"network_requested":False}
            self.stdout.write(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de revisión no completada.") from None
