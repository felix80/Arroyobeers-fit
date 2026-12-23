"""Supervised copy of the owner's legacy credential; no disclosure or deletion."""
import hmac
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError

from training import garmin_credentials as vault
from training.garmin_personal import load_config,GarminError
from training.garmin_queue import lock
from training.garmin_individual import cancellation_pending


class Command(BaseCommand):
    help="Copia la conexión personal existente al almacén individual, sin mostrar la clave."

    def add_arguments(self,parser):
        parser.add_argument("username")
        parser.add_argument("--consent-own-account",action="store_true")
        parser.add_argument("--legacy-worker-stopped",action="store_true")

    def handle(self,*args,**options):
        if not options["consent_own_account"] or not options["legacy_worker_stopped"]:
            raise CommandError("Confirma titularidad y detención previa del trabajador antiguo.")
        try:
            root,key=vault.storage()
            cfg=load_config()
            if cfg["username"]!=options["username"]:raise ValueError()
            u=vault.owner(get_user_model().objects.get(username=cfg["username"]))
            with lock(root,f"{u.pk}.lock",blocking=False) as free:
                if not free or cancellation_pending(root,u):raise ValueError()
                row=vault.own_row(root,key,u)
                if row is not None:
                    if not hmac.compare_digest(row["api_key"],cfg["api_key"]):raise ValueError()
                    self.stdout.write("Conexión ya copiada; no se cambia su generación.")
                    return
                result=vault.connect_locked(root,key,u,cfg["api_key"],same_account_confirmed=True)
                if not result.get("saved"):raise ValueError()
                self.stdout.write("Conexión verificada y copiada. Archivo antiguo no eliminado; consentimientos no transferidos.")
        except (vault.CredentialError,GarminError,OSError,ValueError,get_user_model().DoesNotExist):
            raise CommandError("Migración no completada; no se muestran credenciales.") from None
