"""Private read-only availability audit; no network, personal values or writes."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from training.local_coach import prepare_draft,VERSION
from cycling_library.catalog import CATALOG

class Command(BaseCommand):
    help="Audita familias de sesiones y opciones del entrenador sin guardar entrenamientos."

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
            out={"version":VERSION,"library_families":len(CATALOG),
                 "review_options_by_mode":config.get("mode_choices",{}),
                 "review_options_count":len(config.get("choices",{})),
                 "planning_state":result.get("interruption",{}).get("status","blocked"),
                 "requires_review":True,"physiological_validation":False,
                 "automatic_decision":False,"workouts_modified":False,
                 "private_values_exported":False,"network_requested":False}
            self.stdout.write(json.dumps(out,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de biblioteca no completada.") from None
