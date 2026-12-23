"""Local read-only diagnostic; optional transient rehearsal of the existing backup."""
import json
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.migrations.loader import MigrationLoader
from training.infrastructure import report
from training.local_coach import VERSION


class Command(BaseCommand):
    help="Informe privado de recursos, colas, discos y restauración en copia temporal."

    def add_arguments(self,parser):
        parser.add_argument("--verify-restore",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or settings.DATABASES["default"]["ENGINE"]!="django.db.backends.sqlite3":
            raise CommandError("Requiere SQLite y entorno privado DEBUG=0.")
        try:
            expected=MigrationLoader(None).graph.nodes
            data=report(expected,options["verify_restore"])
            self.stdout.write(json.dumps({"version":VERSION,**data},indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Diagnóstico no completado; no se muestran datos privados.") from None
