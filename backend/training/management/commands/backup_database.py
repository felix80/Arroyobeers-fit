from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from training.maintenance import backup_dir, snapshot, prune_backups
import sqlite3


class Command(BaseCommand):
    help = "Copia online privada de SQLite; conserva las siete últimas copias automáticas."

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=7)

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if settings.DEBUG or db["ENGINE"] != "django.db.backends.sqlite3" or not 1 <= options["keep"] <= 90:
            raise CommandError("Requiere SQLite, DEBUG=0 y retención entre 1 y 90.")
        try:
            path = snapshot(db["NAME"], backup_dir())
            prune_backups(backup_dir(), options["keep"])
        except (OSError, ValueError, sqlite3.Error):
            raise CommandError("No se pudo completar la copia o la retención. Comprueba permisos, espacio e integridad.") from None
        self.stdout.write(self.style.SUCCESS(f"Copia verificada: {path.name} ({path.stat().st_size} bytes)"))
