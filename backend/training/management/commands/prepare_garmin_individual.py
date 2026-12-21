"""Provision private individual vault and separate evidence keys without secrets output."""
import os
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from training import garmin_credentials as vault
from training.maintenance import private_dir,private_file
from training.activity_series import load_key
from training.garmin_wellness import KEY_PATH,load_recovery_key
from training.models import ActivitySeries,GarminRecoveryConsent


def provision_key(path,*,allow_create):
    private_dir(path.parent)
    if path.exists() or path.is_symlink():
        private_file(path)
        if path.stat().st_nlink!=1 or path.stat().st_size!=32:raise ValueError()
        return
    if not allow_create:raise ValueError()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(os.urandom(32));stream.flush();os.fsync(stream.fileno())
        vault.fsync_dir(path.parent)
    except Exception:
        path.unlink(missing_ok=True)
        raise


class Command(BaseCommand):
    help="Prepara claves privadas sin mostrar secretos, sin importar ni activar consentimientos."

    def add_arguments(self,parser):
        parser.add_argument("--initialize",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not settings.GARMIN_INDIVIDUAL_ENABLED or not options["initialize"]:
            raise CommandError("Requiere modo individual privado y confirmación de inicialización.")
        try:
            root=Path(settings.GARMIN_INDIVIDUAL_ROOT)
            key=Path(settings.GARMIN_INDIVIDUAL_KEY_FILE)
            from training.activity_series import KEY_PATH as series_key
            if (not root.is_absolute() or not key.is_absolute() or root.resolve()!=root
                or key.resolve()!=key or root in key.parents or root==key
                or len({key.resolve(),KEY_PATH.resolve(),series_key.resolve()})!=3
                or any(root==p.resolve() or root in p.resolve().parents for p in (KEY_PATH,series_key))):
                raise ValueError()
            private_dir(root)
            provision_key(key,allow_create=not any(root.iterdir()))
            vault.storage()
            provision_key(KEY_PATH,allow_create=not GarminRecoveryConsent.objects.exists())
            load_recovery_key()
            provision_key(series_key,allow_create=not ActivitySeries.objects.exists())
            load_key()
            self.stdout.write("Almacén y claves privadas disponibles. Sin consentimientos ni importación.")
        except (OSError,ValueError,vault.CredentialError):
            raise CommandError("No se pudo preparar el almacén; no se sustituyen claves ausentes con evidencia existente.") from None
