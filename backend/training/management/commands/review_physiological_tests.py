"""Run an explicitly owner-reviewed, read-only physiological experiment."""
import json
import sys
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.activity_series import load_key
from training.physiology_review import review


class Command(BaseCommand):
    help="Revisa pruebas seleccionadas mediante JSON local por stdin. No actualiza referencias."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--consent-own-account",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True,is_superuser=False)
            if user.username.lower()=="demo":
                raise ValueError("demo")
            raw=sys.stdin.read(32769)
            if len(raw)>32768:
                raise ValueError("input too large")
            data=json.loads(raw)
            result=review(user,load_key(),timezone.localdate(),data)
            self.stdout.write(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Revisión no completada; comprueba el protocolo, las fechas y las ventanas.") from None
