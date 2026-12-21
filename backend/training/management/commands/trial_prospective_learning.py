"""Synthetic isolated prospective lifecycle; never opens an athlete database."""
import json
from django.core.management.base import BaseCommand, CommandError
from training.prospective_trial import run_trial


class Command(BaseCommand):
    help="Ensayo cifrado de observaciones, predicción y puntuación ficticias. Sin Garmin ni producción."

    def add_arguments(self,parser):
        parser.add_argument("--synthetic-only",action="store_true")

    def handle(self,*args,**options):
        if not options["synthetic_only"]:
            raise CommandError("Solo se admite el ensayo sintético aislado.")
        try:
            self.stdout.write(json.dumps(run_trial(),indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Ensayo prospectivo no completado.") from None
