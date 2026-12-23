"""Owner-authorized, read-only temporal validation; no prediction values printed."""
import json
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from cycling_engine import InputError
from training.learning_consent import authorized_archive


class Command(BaseCommand):
    help = "Evaluación temporal aislada de observaciones comparables revisadas"

    def add_arguments(self, parser):
        for name in ("username","load-metric","outcome-metric","load-context","outcome-context"):
            parser.add_argument("--"+name,required=True)
        parser.add_argument("--owner-consent-and-context-reviewed",action="store_true",required=True)

    def handle(self,*args,**opt):
        if not opt["owner_consent_and_context_reviewed"]:
            raise CommandError("Falta autorización específica")
        try:
            user=get_user_model().objects.get(username=opt["username"],is_active=True)
            with authorized_archive(user) as (owner,archive):
                r=archive.evaluate(owner.pk,str(timezone.localdate()),opt["load_metric"],opt["outcome_metric"],
                    opt["load_context"],opt["outcome_context"],consented=True,context_reviewed=True)
            self.stdout.write(json.dumps({k:r[k] for k in ("status","coverage","automatic_training_decision")}))
        except (InputError,OSError,get_user_model().DoesNotExist):
            raise CommandError("Comprueba consentimiento, archivo, métricas y contexto.") from None
