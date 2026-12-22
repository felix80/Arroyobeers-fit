"""Owner-authorized read-only audit, no health values or writes."""
import json
from collections import Counter
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from cycling_library.modalities import COMPETITION_CHOICES
from training.local_coach import prepare_draft,VERSION

class Command(BaseCommand):
    help="Audita la disponibilidad de modalidades y de entornos declarados."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--consent-own-account",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True,is_superuser=False)
            if user.username.lower()=="demo":raise ValueError("demo")
            result=prepare_draft(user,timezone.localdate())
            config=result.get("structure_options",{})
            modality=config.get("modality_context",{})
            counts=Counter(modality.get("training_venues",{}).values())
            self.stdout.write(json.dumps({
                "version":VERSION,"supported_competition_modalities":len(COMPETITION_CHOICES),
                "focus_modality":modality.get("discipline"),"focus_source":modality.get("source","unknown"),
                "declared_indoor_days":counts["indoor"],"declared_outdoor_days":counts["outdoor"],
                "review_options_by_mode":config.get("mode_choices",{}),
                "planning_state":result.get("interruption",{}).get("status","blocked"),
                "inferred_actual_venue":False,"cross_sensor_calibration":False,
                "automatic_decision":False,"workouts_modified":False,"network_requested":False
            },indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de modalidad no completada.") from None
