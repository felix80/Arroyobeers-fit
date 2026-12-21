from django.conf import settings
import getpass
import json
import os
import tempfile
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand,CommandError
from training.garmin_personal import CONFIG,valid_key,PersonalAPI,GarminError,load_config

class Command(BaseCommand):
    help="Configura localmente una única cuenta propia y su clave Garmin personal. Nunca acepta una clave por argumentos."
    def add_arguments(self,parser):
        parser.add_argument("username")
    def handle(self,*args,**opts):
        if settings.GARMIN_INDIVIDUAL_ENABLED:
            raise CommandError("Modo individual activo; no se modifica la conexión antigua.")
        if settings.DEBUG:
            raise CommandError("Configura el entorno privado de producción antes de introducir credenciales personales.")
        username=opts["username"]
        if username.lower()=="demo" or not username.strip():
            raise CommandError("Elige una cuenta personal distinta de demo.")
        try:
            if CONFIG.exists() and load_config()["username"]!=username:
                raise CommandError("El piloto admite una sola cuenta personal; no se sustituirá su propietario.")
        except GarminError as exc:
            raise CommandError(str(exc)) from None
        if input("Confirma que los datos y la clave Garmin son tuyos (SI): ")!="SI":
            raise CommandError("Cancelado.")
        user=get_user_model().objects.filter(username=username).first()
        if user and (user.is_superuser or not user.is_active):
            raise CommandError("Usa una cuenta personal activa sin privilegios de administración.")
        password=None
        if user is None:
            password=getpass.getpass("Nueva contraseña de Arroyobeers-fit: ")
            if password!=getpass.getpass("Repite la contraseña: "):
                raise CommandError("Las contraseñas no coinciden.")
            try:
                validate_password(password,user=get_user_model()(username=username))
            except ValidationError:
                raise CommandError("Utiliza una contraseña más robusta.") from None
        key=getpass.getpass("Clave personal Garmin (no se mostrará): ").strip()
        if not valid_key(key):
            raise CommandError("Formato de clave no válido.")
        try:
            PersonalAPI(key).authenticate()
        except GarminError as exc:
            raise CommandError(str(exc)) from None
        if user is None:
            get_user_model().objects.create_user(username=username,password=password)
        CONFIG.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
        os.chmod(CONFIG.parent,0o700)
        # mkstemp uses 0600; replace atomically so a failed rotation leaves original config intact.
        fd,name=tempfile.mkstemp(dir=CONFIG.parent)
        try:
            with os.fdopen(fd,"w") as stream:
                json.dump({"username":username,"api_key":key},stream)
            os.replace(name,CONFIG)
        finally:
            if os.path.exists(name):
                os.unlink(name)
        self.stdout.write(self.style.SUCCESS("Clave Garmin validada y guardada localmente con permisos privados. No se ha descargado actividad todavía."))
