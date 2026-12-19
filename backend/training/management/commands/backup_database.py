from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from training.maintenance import backup_dir, save_latest_backup
import sqlite3


class Command(BaseCommand):
    help = "Copia online privada de SQLite; conserva solo la última copia automática verificada."

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if settings.DEBUG or db["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("Requiere SQLite y DEBUG=0.")
        try:
            path = save_latest_backup(db["NAME"], backup_dir())
        except (OSError, ValueError, sqlite3.Error):
            raise CommandError("No se pudo completar la copia o la retención. Comprueba permisos, espacio e integridad.") from None
        self.stdout.write(self.style.SUCCESS(f"Copia verificada: {path.name} ({path.stat().st_size} bytes)"))
