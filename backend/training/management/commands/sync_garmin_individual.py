"""Execute queued individual jobs. No legacy credential fallback."""
import json
from django.core.management.base import BaseCommand, CommandError
from training.garmin_individual import run_pending, enqueue_due


class Command(BaseCommand):
    help="Procesa solicitudes individuales pendientes, sin mostrar datos privados."

    def add_arguments(self,parser):
        parser.add_argument("--max-jobs",type=int,default=3)
        parser.add_argument("--enqueue-due",action="store_true")

    def handle(self,*args,**options):
        try:
            scheduled=enqueue_due() if options["enqueue_due"] else {}
            result={**scheduled,**run_pending(options["max_jobs"])}
        except Exception:
            raise CommandError("Trabajador individual no disponible.") from None
        self.stdout.write(json.dumps(result,sort_keys=True))
