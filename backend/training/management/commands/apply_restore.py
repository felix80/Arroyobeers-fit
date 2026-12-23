"""Explicit offline restoration; refuses active services and in-use database."""
from pathlib import Path
import re
import sqlite3
import subprocess
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.db.migrations.loader import MigrationLoader
from training.maintenance import restore_offline


STOPPED = ("arroyobeers-garmin-individual.timer", "arroyobeers-garmin-individual.service", "arroyobeers-api.service", "arroyobeers-garmin.timer", "arroyobeers-garmin.path", "arroyobeers-garmin.service", "arroyobeers-backup.timer", "arroyobeers-backup.service")


def assert_offline(live):
    for unit in STOPPED:
        ret = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=5)
        if ret.stdout.strip() != "inactive":
            raise ValueError("Detén todos los servicios que escriben en la base de datos.")
    if live.exists():
        ret = subprocess.run(["fuser", "-s", "--", str(live)], capture_output=True, timeout=5)
        if ret.returncode != 1:
            raise ValueError("No se puede confirmar que nadie tenga abierta la base de datos.")


class Command(BaseCommand):
    help = "Aplica una restauración preparada, solo offline y con confirmación explícita. Crea copia de emergencia."

    def add_arguments(self, parser):
        parser.add_argument("prepared", type=Path)
        parser.add_argument("--confirm", action="store_true")

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if not options["confirm"] or settings.DEBUG or db["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("Requiere SQLite, DEBUG=0 y --confirm. Detén antes API y temporizadores.")
        prepared = options["prepared"]
        restore_dir = Path.home() / "backups-arroyobeers" / "restore"
        if prepared.parent.resolve() != restore_dir.resolve() or not re.fullmatch(r"restore-ready-\d{8}T\d{12}Z\.sqlite3", prepared.name):
            raise CommandError("Selecciona una copia creada antes con prepare_restore.")
        live = Path(db["NAME"])
        connections.close_all()
        try:
            assert_offline(live)
            required = MigrationLoader(None).graph.nodes
            emergency = restore_offline(prepared, live, required, exact_schema=True)
        except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired):
            raise CommandError("Restauración no confirmada. No reinicies los servicios hasta verificar el estado y la copia de emergencia.") from None
        if emergency:
            self.stdout.write(f"Copia de emergencia: {emergency}")
        self.stdout.write(self.style.SUCCESS("Copia verificada instalada. Ejecuta check y verifica antes de reactivar servicios."))
