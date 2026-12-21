from pathlib import Path
import shutil
import subprocess
from django.conf import settings
from django.core.management.base import BaseCommand
from training.maintenance import backup_dir, retained_backups, read_sync_events


def number(path):
    try:
        return float(Path(path).read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def service_state(unit):
    try:
        result = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=3)
        value = result.stdout.strip()
        return value if value in ("active", "inactive", "failed", "activating", "deactivating", "reloading") else "desconocido"
    except (OSError, subprocess.TimeoutExpired):
        return "desconocido"


def meminfo():
    try:
        rows = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            if key in ("MemTotal", "MemAvailable"):
                rows[key] = int(value.split()[0]) // 1024
        return rows
    except (OSError, ValueError, IndexError):
        return {}


class Command(BaseCommand):
    help = "Resumen local de recursos, servicios, copias y sincronización; sin datos deportivos ni secretos."

    def handle(self, *args, **options):
        temp = number("/sys/class/thermal/thermal_zone0/temp")
        uptime = number("/proc/uptime")
        mem = meminfo()
        disk = shutil.disk_usage(settings.BASE_DIR)
        self.stdout.write(f"Temperatura: {temp / 1000:.1f} °C" if temp is not None else "Temperatura: no disponible")
        self.stdout.write(f"Tiempo activo: {uptime / 3600:.1f} h" if uptime is not None else "Tiempo activo: no disponible")
        self.stdout.write(f"RAM disponible: {mem.get('MemAvailable', '?')} / {mem.get('MemTotal', '?')} MiB")
        self.stdout.write(f"Disco disponible: {disk.free / 2**30:.2f} / {disk.total / 2**30:.2f} GiB")
        for unit in ("arroyobeers-api.service", "caddy.service", "arroyobeers-garmin-individual.timer", "arroyobeers-garmin-individual.service", "arroyobeers-garmin.timer", "arroyobeers-duckdns.timer", "arroyobeers-backup.timer"):
            self.stdout.write(f"{unit}: {service_state(unit)}")
        try:
            files = retained_backups(backup_dir())
            self.stdout.write(f"Copias automáticas: {len(files)}")
            if files:
                self.stdout.write(f"Última copia: {files[0].name} ({files[0].stat().st_size} bytes)")
        except (OSError, ValueError):
            self.stdout.write("Copias: no se pudo comprobar el directorio.")
        try:
            if settings.GARMIN_INDIVIDUAL_ENABLED or service_state("arroyobeers-garmin-individual.timer")=="active":
                self.stdout.write("Garmin individual: consulta el estado de cada conexión en la aplicación. El servicio se detiene entre ejecuciones.")
                return
            events = read_sync_events()
            if events:
                for event in events[-5:]:
                    counts = event.get("counts", {})
                    self.stdout.write(f"Garmin: {event['utc']} | {event['status']} | {counts}")
            else:
                self.stdout.write("Garmin: todavía no hay registro de esta versión.")
        except (OSError, ValueError, TypeError, KeyError):
            self.stdout.write("Garmin: registro local no disponible.")
