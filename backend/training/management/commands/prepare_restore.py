from pathlib import Path
import sqlite3
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from training.maintenance import snapshot


class Command(BaseCommand):
    help = "Verifica una copia y prepara una restauración separada; no toca la base activa."

    def add_arguments(self, parser):
        parser.add_argument("backup", type=Path)

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if settings.DEBUG or db["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("Requiere SQLite y DEBUG=0.")
        try:
            source = options["backup"]
            if Path(db["NAME"]).exists() and source.samefile(db["NAME"]):
                raise ValueError("La fuente es la base activa.")
            path = snapshot(source, Path.home() / "backups-arroyobeers" / "restore", prefix="restore-ready", revoke_sessions=True)
        except (OSError, ValueError, sqlite3.Error):
            raise CommandError("No se pudo preparar la restauración. Revisa archivo, permisos e integridad.") from None
        self.stdout.write(self.style.SUCCESS("Copia de restauración verificada, sin sesiones ni tokens activos:"))
        self.stdout.write(str(path))
        self.stdout.write("No se ha cambiado la base de datos activa.")
