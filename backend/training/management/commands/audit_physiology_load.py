"""Local load scenario report using encrypted private evidence."""
import json
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.activity_series import load_key
from training.physiology_load import report


class Command(BaseCommand):
    help="Audita trabajo, NP y escenarios de carga sobre series FIT existentes."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--consent-own-account",action="store_true")
        parser.add_argument("--cache",action="store_true")
        parser.add_argument("--as-of")
        parser.add_argument("--all",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True,is_superuser=False)
            today=timezone.localdate()
            as_of=date.fromisoformat(options["as_of"]) if options["as_of"] else today
            if user.username.lower()=="demo" or as_of>today or as_of.toordinal()<=3660:raise ValueError()
            result=report(user,load_key(),as_of,write_cache=options["cache"],
                          days=3660 if options["all"] else 365)
            self.stdout.write(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de carga no completada; comprueba el archivo y la configuración local.") from None
