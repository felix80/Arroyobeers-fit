"""Offline owner-only aggregate audit and explicit candidate registration."""
import json
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from training.activity_series import prepare_key
from training.device_audit import scan, register
from training.garmin_personal import load_config
from training.garmin_queue import GarminQueue, lock


class Command(BaseCommand):
    help = "Revisa candidatos a dispositivos en el archivo local, sin contactar Garmin."

    def add_arguments(self, parser):
        parser.add_argument("--consent-own-account", action="store_true")
        parser.add_argument("--review-date")
        parser.add_argument("--identify")
        parser.add_argument("--label")
        parser.add_argument("--device-type")
        parser.add_argument("--confirm-device-identity", action="store_true")

    def handle(self, *args, **options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Se requiere entorno privado y consentimiento de la cuenta propia.")
        identifying = bool(options["identify"])
        if identifying != bool(options["confirm_device_identity"]) or (
                identifying and not all(options[k] for k in ("review_date", "label", "device_type"))) or (
                not identifying and (options["label"] or options["device_type"])):
            raise CommandError("Identificación requiere alias, fecha, etiqueta, tipo y confirmación explícita.")
        try:
            day = date.fromisoformat(options["review_date"]) if options["review_date"] else None
            queue = GarminQueue()
            with lock(queue.root, ".garmin-sync.lock", blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg = load_config()
                user = get_user_model().objects.get(username=cfg["username"], is_active=True, is_superuser=False)
                if user.username.lower() == "demo":
                    raise CommandError("Cuenta no admisible.")
                key = prepare_key(user.pk)
                report, reviewed = scan(user, key, review_date=day)
                if identifying:
                    if report["failed"] or len(report["review_sessions"]) != 1:
                        raise CommandError("Se requiere una sola actividad en esa fecha y un archivo íntegro.")
                    report["identity_registration"] = register(
                        user, reviewed, options["identify"], options["label"], options["device_type"], day)
                self.stdout.write(json.dumps(report, indent=2, allow_nan=False))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Auditoría no completada; no se muestran datos privados.") from None
