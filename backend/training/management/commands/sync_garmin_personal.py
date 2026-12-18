from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.db import IntegrityError
from training.garmin_personal import GarminError,PersonalAPI,load_config,sync

class Command(BaseCommand):
    help="Sincroniza automáticamente las actividades de la única cuenta personal configurada localmente."
    def add_arguments(self,parser):
        parser.add_argument("--days",type=int,default=14)
        parser.add_argument("--progress",action="store_true")
        parser.add_argument("--backfill-hr",action="store_true")
        parser.add_argument("--backfill-power",action="store_true")
        parser.add_argument("--max-pages",type=int,default=25)
    def handle(self,*args,**options):
        if settings.DEBUG:
            raise CommandError("Detén el servidor de pruebas y utiliza DJANGO_DEBUG=0 antes de sincronizar datos personales.")
        try:
            cfg=load_config()
            user=get_user_model().objects.get(username=cfg["username"],is_active=True,is_superuser=False)
            if user.username=="demo":
                raise GarminError("No se guardan datos Garmin personales en la cuenta demo.")
            result=sync(PersonalAPI(cfg["api_key"]),user,options["days"],options["max_pages"],options["backfill_power"],self.stdout.write if options["progress"] else None,options["backfill_hr"])
        except get_user_model().DoesNotExist:
            raise CommandError("No existe la cuenta personal activa configurada.") from None
        except GarminError as exc:
            raise CommandError(str(exc)) from None
        except IntegrityError:
            raise CommandError("Conflicto de actividad; repite la sincronización.") from None
        self.stdout.write(self.style.SUCCESS("Garmin: "+", ".join(f"{k}={v}" for k,v in result.items())))
