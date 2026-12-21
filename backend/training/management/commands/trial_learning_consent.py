"""Synthetic persistent consent trial, never modifies application database."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from training.learning_consent_trial import run_trial


class Command(BaseCommand):
    help="Ensayo de consentimiento de aprendizaje en una BD y carpetas desechables."

    def add_arguments(self,parser):
        parser.add_argument("--synthetic-only",action="store_true")
        parser.add_argument("--isolated-worker",action="store_true")

    def handle(self,*args,**options):
        if not options["synthetic_only"]:
            raise CommandError("Solo se admite el ensayo sintético aislado.")
        try:
            if options["isolated_worker"]:
                root=getattr(settings,"LEARNING_TRIAL_ROOT",None)
                if root is None or settings.DATABASES["default"]["NAME"]!=root/"trial.sqlite3" or settings.SCIENTIFIC_LEARNING_ARCHIVE_ROOT!=str(root/"archives") or settings.SCIENTIFIC_LEARNING_ANCHOR_ROOT!=str(root/"anchors"):
                    raise ValueError("isolated worker requires trial settings")
                self.stdout.write(json.dumps(run_trial(),allow_nan=False))
                return
            if hasattr(settings,"LEARNING_TRIAL_ROOT"):
                raise ValueError("nested trial")
            with TemporaryDirectory(prefix="arroyobeers-learning-consent-trial-") as tmp:
                env=os.environ.copy()
                env.update(DJANGO_SETTINGS_MODULE="config.learning_trial_settings",
                           ARROYOBEERS_LEARNING_TRIAL_ROOT=str(Path(tmp).resolve()),
                           DJANGO_SECRET_KEY=os.urandom(48).hex(),DJANGO_DEBUG="0",DJANGO_PUBLIC_API="0")
                env.pop("POSTGRES_HOST",None)
                runner=[sys.executable,str(settings.BASE_DIR/"manage.py")]
                options_sub={"cwd":settings.BASE_DIR,"env":env,"capture_output":True,"text":True,
                             "check":True,"timeout":180,"umask":0o077}
                subprocess.run(runner+["migrate","--noinput"],**options_sub)
                p=subprocess.run(runner+["trial_learning_consent","--synthetic-only","--isolated-worker"],**options_sub)
                result=json.loads(p.stdout)
            result["isolated_directory_removed"]=not Path(tmp).exists()
            self.stdout.write(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Ensayo de consentimiento no completado.") from None
