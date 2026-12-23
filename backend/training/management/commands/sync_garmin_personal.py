from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.db import IntegrityError
from training.maintenance import record_sync_event
from training.garmin_queue import GarminQueue, lock
from training.garmin_personal import GarminError,PersonalAPI,load_config,sync

class Command(BaseCommand):
    help="Sincroniza automáticamente las actividades de la única cuenta personal configurada localmente."
    def add_arguments(self,parser):
        parser.add_argument("--days",type=int,default=14)
        parser.add_argument("--progress",action="store_true")
        parser.add_argument("--backfill-hr",action="store_true")
        parser.add_argument("--backfill-power",action="store_true")
        parser.add_argument("--max-pages",type=int,default=25)
        parser.add_argument("--capture-series",action="store_true")
        parser.add_argument("--consent-own-account",action="store_true")
    def record(self,status,result=None):
        try:
            record_sync_event(status,result)
        except (OSError, ValueError, TypeError):
            self.stderr.write("Garmin: no se pudo guardar el diagnóstico local.")
    def handle(self,*args,**options):
        if settings.GARMIN_INDIVIDUAL_ENABLED:
            raise CommandError("Modo individual activo; utiliza el trabajador individual.")
        if settings.DEBUG:
            raise CommandError("Detén el servidor de pruebas y utiliza DJANGO_DEBUG=0 antes de sincronizar datos personales.")
        if options["capture_series"] and not options["consent_own_account"]:
            raise CommandError("El archivo FIT requiere consentimiento explícito de la cuenta propia.")
        # Do not overlap a console import, timer run or user-requested full history.
        queue=GarminQueue()
        with lock(queue.root,".garmin-sync.lock",blocking=False) as acquired:
            if not acquired:
                self.stdout.write("Garmin: ya hay una sincronización en curso.")
                return
            self.run_sync(queue,options)

    def run_sync(self,queue,options):
        self.record("started")
        full=False
        counts={}
        user=None
        def progress(result):
            nonlocal counts
            counts=result
            queue.update(user.pk,"running",counts)
        try:
            cfg=load_config()
            user=get_user_model().objects.get(username=cfg["username"],is_active=True,is_superuser=False)
            if user.username=="demo":
                raise GarminError("No se guardan datos Garmin personales en la cuenta demo.")
            series_capture=None
            if options["capture_series"]:
                from training.activity_series import capture, prepare_key
                key=prepare_key(user.pk)
                series_capture=lambda activity,raw: capture(activity,user.pk,raw,key,settings.TIME_ZONE)
            full=queue.claim(user.pk)
            client=PersonalAPI(cfg["api_key"])
            result=sync(client,user,None if full else options["days"],options["max_pages"],options["backfill_power"],self.stdout.write if options["progress"] else None,options["backfill_hr"], on_progress=progress if full else None, **({"series_capture":series_capture} if series_capture else {}))
            if full:
                queue.update(user.pk,"partial" if result["skipped"] else "completed",result,
                             "Algunas actividades no se pudieron importar. Pulsa Actualizar para reintentar." if result["skipped"] else None)
        except get_user_model().DoesNotExist:
            queue.fail_pending()
            self.record("account_invalid")
            raise CommandError("No existe la cuenta personal activa configurada.") from None
        except GarminError as exc:
            if full: queue.update(user.pk,"partial",counts,str(exc))
            elif user is None: queue.fail_pending()
            self.record("garmin_error")
            raise CommandError(str(exc)) from None
        except IntegrityError:
            if full: queue.update(user.pk,"partial",counts,"Conflicto de actividad. Reintenta.")
            self.record("db_conflict")
            raise CommandError("Conflicto de actividad; repite la sincronización.") from None
        except KeyboardInterrupt:
            if full: queue.update(user.pk,"partial",counts,"Sincronización interrumpida. Reintenta.")
            self.record("interrupted")
            raise CommandError("Sincronización interrumpida.") from None
        except Exception:
            if full: queue.update(user.pk,"partial",counts,"Error de sincronización. Reintenta.")
            self.record("unexpected")
            raise CommandError("Error inesperado en la sincronización. No se han registrado datos privados.") from None
        # Optional wellness channel uses the same serialized worker and
        # credential. A wellness failure never marks activity import as failed.
        try:
            from training.garmin_wellness import sync_recovery
            sync_recovery(client,user,cfg)
        except Exception:
            self.stderr.write("Garmin recuperación: no se pudo completar la comprobación; sin detalles privados.")
        self.record("ok",result)
        self.stdout.write(self.style.SUCCESS("Garmin: "+", ".join(f"{k}={v}" for k,v in result.items())))
