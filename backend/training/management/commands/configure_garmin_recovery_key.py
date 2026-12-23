"""Provision a separate local key, never display secrets or fetch Garmin data."""
import os
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from training.garmin_wellness import KEY_PATH,load_recovery_key
from training.maintenance import private_dir
from training.garmin_personal import load_config,GarminError
from cycling_engine import InputError

class Command(BaseCommand):
    help="Crea la clave de cifrado de recuperación local. No activa el consentimiento."
    def handle(self,*args,**kwargs):
        if settings.DEBUG:raise CommandError("Usa el entorno privado de producción.")
        try:
            load_config()
            private_dir(KEY_PATH.parent)
            try:
                fd=os.open(KEY_PATH,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
            except FileExistsError:
                load_recovery_key()
                self.stdout.write("Clave de recuperación ya configurada; no se sustituye.")
                return
            try:
                with os.fdopen(fd,"wb") as stream:
                    stream.write(os.urandom(32));stream.flush();os.fsync(stream.fileno())
            except Exception:
                KEY_PATH.unlink(missing_ok=True)
                raise
            self.stdout.write("Clave de recuperación creada; el titular debe autorizar la recuperación por separado.")
        except (GarminError,InputError,OSError,ValueError,TypeError):
            raise CommandError("No se pudo configurar la clave de recuperación.") from None
