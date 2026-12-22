"""Aggregate-only owner-authorized audit. No archive mutations or network."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from training.followup import report
from training.local_coach import VERSION


class Command(BaseCommand):
    help="Audita el seguimiento de sesiones y disponibilidad de aprendizaje."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--consent-own-account",action="store_true")

    def handle(self,*args,**opt):
        if settings.DEBUG or not opt["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            user=get_user_model().objects.get(username=opt["username"],is_active=True,is_superuser=False)
            if user.username.lower()=="demo":raise ValueError("demo")
            r=report(user,timezone.localdate(),include_tickets=False)
            r.pop("rows")
            r.update(version=VERSION,private_session_rows_exported=False,network_requested=False)
            self.stdout.write(json.dumps(r,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de seguimiento no completada.") from None
