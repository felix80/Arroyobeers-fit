"""One-owner, read-only phase 25 diagnostic. No raw activity rows exported."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.garmin_personal import PersonalAPI, load_config
from training.garmin_queue import GarminQueue, lock
from cycling_calibration_audit import run_live
from cycling_engine.metrics import number
from cycling_longitudinal.pilot import dates90


class Command(BaseCommand):
    help = "Auditoría de 90 fechas cerradas: calibraciones candidatas, sensores y temporización; no modifica el historial."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", required=True)
        parser.add_argument("--ftp-reference", type=float, required=True)
        parser.add_argument("--hrmax-reference", type=float, required=True)
        parser.add_argument("--consent-own-account", action="store_true")

    def handle(self, *args, **options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento explícito de la cuenta propia.")
        try:
            as_of=options["as_of"]
            dates90(as_of)
            if as_of>timezone.localdate().isoformat():
                raise ValueError("future date")
            ftp=number(options["ftp_reference"],"FTP reference",minimum=1,maximum=3000)
            hrmax=number(options["hrmax_reference"],"HRmax reference",minimum=1,maximum=300)
            queue=GarminQueue()
            with lock(queue.root,".garmin-sync.lock",blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta más tarde.")
                cfg=load_config()
                user=get_user_model().objects.get(username=cfg["username"],is_active=True,is_superuser=False)
                if user.username.lower()=="demo":
                    raise CommandError("La cuenta demo no admite esta auditoría.")
                client=PersonalAPI(cfg["api_key"])
                client.authenticate()
                self.stderr.write("Autenticación correcta. Auditando FIT en memoria; no se modifican actividades.")
                report=run_live(client,user.pk,user.pk,as_of,"Europe/Madrid",ftp,hrmax,consented=True,include_config_timeline=False)
                self.stdout.write(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Auditoría no completada; no se muestran datos privados ni credenciales.") from None
