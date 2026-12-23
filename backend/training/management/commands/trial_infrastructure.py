"""Measure concurrent synthetic API requests without opening the real database."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from training.infrastructure_trial import run_trial


class Command(BaseCommand):
    help="Ensayo aislado de 20 cuentas sintéticas y 4 ráfagas HTTP privadas, sin Garmin."

    def add_arguments(self,parser):
        parser.add_argument("--synthetic-only",action="store_true")
        parser.add_argument("--isolated-worker",action="store_true")

    def handle(self,*args,**options):
        if not options["synthetic_only"]:
            raise CommandError("Solo se admite el ensayo sintético aislado.")
        try:
            if options["isolated_worker"]:
                root=getattr(settings,"INFRA_TRIAL_ROOT",None)
                if (root is None or settings.DATABASES["default"]["NAME"]!=root/"trial.sqlite3"
                    or settings.GARMIN_INDIVIDUAL_ENABLED or settings.GARMIN_RECOVERY_ENABLED
                    or settings.SCIENTIFIC_LEARNING_ENABLED):
                    raise ValueError()
                self.stdout.write(json.dumps(run_trial(root),allow_nan=False))
                return
            if hasattr(settings,"INFRA_TRIAL_ROOT"):raise ValueError()
            with TemporaryDirectory(prefix="arroyobeers-infra-trial-") as tmp:
                root=Path(tmp).resolve()
                # Do not inherit provider, database or production secrets.
                env={k:v for k,v in os.environ.items() if not k.startswith(("DJANGO_","POSTGRES_","ARROYOBEERS_"))}
                env.update(DJANGO_SETTINGS_MODULE="config.infrastructure_trial_settings",
                           ARROYOBEERS_INFRA_TRIAL_ROOT=str(root),
                           DJANGO_SECRET_KEY=os.urandom(48).hex(),DJANGO_DEBUG="0",
                           DJANGO_PUBLIC_API="1",DJANGO_ALLOWED_HOSTS="testserver")
                runner=[sys.executable,str(settings.BASE_DIR/"manage.py")]
                options_sub={"cwd":settings.BASE_DIR,"env":env,"capture_output":True,"text":True,
                             "check":True,"timeout":600,"umask":0o077}
                subprocess.run(runner+["migrate","--noinput"],**options_sub)
                p=subprocess.run(runner+["trial_infrastructure","--synthetic-only","--isolated-worker"],**options_sub)
                result=json.loads(p.stdout)
            result["isolated_directory_removed"]=not Path(tmp).exists()
            self.stdout.write(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Ensayo aislado no completado; no se muestran datos privados.") from None
