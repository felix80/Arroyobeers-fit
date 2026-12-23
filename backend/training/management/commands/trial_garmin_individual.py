"""Run a 20-account synthetic benchmark on an isolated disposable SQLite DB."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from training.garmin_individual_trial import run_trial


class Command(BaseCommand):
    help="Ensayo de rendimiento de 20 cuentas simuladas, sin acceso Garmin real."

    def add_arguments(self,parser):
        parser.add_argument("--synthetic-only",action="store_true")
        parser.add_argument("--isolated-worker",action="store_true")

    def handle(self,*args,**options):
        if not options["synthetic_only"]:
            raise CommandError("Solo se admite el ensayo sintético aislado.")
        try:
            if options["isolated_worker"]:
                root=getattr(settings,"INDIVIDUAL_TRIAL_ROOT",None)
                if (root is None or settings.DATABASES["default"]["NAME"]!=root/"trial.sqlite3"
                    or settings.GARMIN_INDIVIDUAL_ROOT!=str(root/"vault")
                    or settings.GARMIN_INDIVIDUAL_KEY_FILE!=str(root/"key")):
                    raise ValueError()
                self.stdout.write(json.dumps(run_trial(root),allow_nan=False))
                return
            if hasattr(settings,"INDIVIDUAL_TRIAL_ROOT"):raise ValueError()
            with TemporaryDirectory(prefix="arroyobeers-individual-trial-") as tmp:
                root=Path(tmp).resolve()
                (root/"vault").mkdir(mode=0o700)
                key=root/"key";key.write_bytes(os.urandom(32));key.chmod(0o600)
                env=os.environ.copy()
                env.update(DJANGO_SETTINGS_MODULE="config.garmin_individual_trial_settings",
                           ARROYOBEERS_INDIVIDUAL_TRIAL_ROOT=str(root),
                           DJANGO_SECRET_KEY=os.urandom(48).hex(),DJANGO_DEBUG="0",DJANGO_PUBLIC_API="0")
                env.pop("POSTGRES_HOST",None)
                runner=[sys.executable,str(settings.BASE_DIR/"manage.py")]
                options_sub={"cwd":settings.BASE_DIR,"env":env,"capture_output":True,"text":True,
                             "check":True,"timeout":600,"umask":0o077}
                subprocess.run(runner+["migrate","--noinput"],**options_sub)
                p=subprocess.run(runner+["trial_garmin_individual","--synthetic-only","--isolated-worker"],**options_sub)
                result=json.loads(p.stdout)
            result["isolated_directory_removed"]=not Path(tmp).exists()
            self.stdout.write(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Ensayo multiusuario no completado.") from None
