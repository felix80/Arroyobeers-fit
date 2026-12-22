"""Owner-reviewed recovery outcome and supervised prospective pilot operations."""
import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from cycling_engine import InputError
from cycling_longitudinal.pilot import CHANNELS,metric
from cycling_prospective import PredictionLedger
from training.garmin_wellness import current_recovery_report
from training.learning_consent import authorized_archive
from training.learning_review import CONTEXT


class Command(BaseCommand):
    help="Captura/ejecuta un piloto individual supervisado, sin emitir prescripción."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--operation",required=True,choices=["capture","register","freeze","score"])
        parser.add_argument("--channel",choices=tuple(CHANNELS),required=True)
        parser.add_argument("--context",required=True,help="Alias del contexto revisado; cambiar al cambiar dispositivo/protocolo.")
        parser.add_argument("--owner-consent-and-context-reviewed",action="store_true")

    def handle(self,*args,**opt):
        if not opt["owner_consent_and_context_reviewed"]:
            raise CommandError("Requiere revisión y autorización específica del titular.")
        try:
            u=get_user_model().objects.get(username=opt["username"],is_active=True,is_superuser=False)
            channel,context,op=opt["channel"],opt["context"],opt["operation"]
            outcome=CHANNELS[channel][0]
            with authorized_archive(u) as (owner,a):
                ledger=PredictionLedger(a)
                if op=="capture":
                    today=timezone.localdate()
                    snapshot=current_recovery_report(owner,today)
                    day=str(today-timedelta(days=1))
                    stream=(snapshot or {}).get("days",{}).get(day,{}).get(channel,{})
                    if channel=="sleep" and (stream.get("metrics") or {}).get("provider_window_confirmed") is not True:
                        raise InputError("Sleep window not confirmed")
                    value=metric(stream,channel)
                    if value is None or timezone.localdate()!=today:raise InputError("No current authorized outcome")
                    r=a.append_batch(owner.pk,[{"kind":"outcome","metric":outcome,"date":day,"context":context,
                        "status":"observed","value":value,"reviewed":True}],consented=True)
                    out={"added":r["added"],"unchanged":r["unchanged"]}
                elif op=="register":
                    r=ledger.register_pilot(owner.pk,"duration_minutes",outcome,CONTEXT,context,
                        consented=True,explicit_protocol_review=True)
                    out={"registered":r["registered"],"protocol":r["protocol"]["version"]}
                elif op=="freeze":
                    r=ledger.freeze(owner.pk,"duration_minutes",outcome,CONTEXT,context,
                        consented=True,context_reviewed=True)
                    out={"frozen":r["frozen"],"model_status":r["model_status"]}
                else:
                    # score_due processes every registered context of this owner.
                    # The resulting values are not exported.
                    out={"new_scores":ledger.score_due(owner.pk,consented=True)["new_scores"]}
                out.update(operation=op,automatic_training_decision=False,private_values_exported=False)
            self.stdout.write(json.dumps(out,allow_nan=False))
        except Exception:
            raise CommandError("Operación de piloto no completada; revisa consentimiento, contexto y disponibilidad.") from None
