"""Bounded local owner-only archive enrichment, without altering activity summaries."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from training.activity_series import backfill, prepare_key
from training.garmin_personal import PersonalAPI, load_config
from training.garmin_queue import GarminQueue, lock


class Command(BaseCommand):
    help = "Archiva series FIT en lotes acotados, sin duplicar actividades ni publicar muestras."

    def add_arguments(self, parser):
        parser.add_argument("--consent-own-account", action="store_true")
        parser.add_argument("--init-key", action="store_true")
        parser.add_argument("--limit", type=int, default=5)
        parser.add_argument("--offset", type=int, default=0)

    def handle(self, *args, **options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y consentimiento de la cuenta propia.")
        if not 1 <= options["limit"] <= 20 or options["offset"] < 0:
            raise CommandError("Lote inválido.")
        try:
            queue = GarminQueue()
            with lock(queue.root, ".garmin-sync.lock", blocking=False) as acquired:
                if not acquired:
                    raise CommandError("Sincronización en curso; reintenta.")
                cfg = load_config()
                user = get_user_model().objects.get(username=cfg["username"], is_active=True, is_superuser=False)
                if user.username.lower() == "demo":
                    raise CommandError("Cuenta no admisible.")
                key = prepare_key(user.pk, create=options["init_key"])
                client = PersonalAPI(cfg["api_key"])
                client.authenticate()
                self.stderr.write("Autenticación correcta. Archivando solo FIT pendientes del lote.")
                counts = backfill(client, user, key, settings.TIME_ZONE, limit=options["limit"],
                                  offset=options["offset"], progress=lambda c: self.stderr.write(
                                      f"Revisadas {c['examined']}; archivadas {c['inserted']}; fallidas {c['failed']}."))
                self.stdout.write(json.dumps(counts, indent=2))
        except CommandError:
            raise
        except Exception:
            raise CommandError("Archivo no completado; no se muestran datos privados.") from None
