"""Record a user-confirmed historical FTP without opening the web server."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from training.models import FTPRecord
from training.serializers import FTPRecordSerializer

class Command(BaseCommand):
    help="Registra el FTP real de una cuenta a partir de una fecha confirmada."
    def add_arguments(self,parser):
        parser.add_argument("username")
        parser.add_argument("date")
        parser.add_argument("watts",type=int)
    def handle(self,*args,**options):
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True)
        except get_user_model().DoesNotExist:
            raise CommandError("Cuenta activa no encontrada.") from None
        serializer=FTPRecordSerializer(data={"date":options["date"],"watts":options["watts"]})
        if not serializer.is_valid():
            raise CommandError(str(serializer.errors))
        data=serializer.validated_data
        FTPRecord.objects.update_or_create(user=user,date=data["date"],defaults={"watts":data["watts"]})
        self.stdout.write(self.style.SUCCESS("FTP histórico registrado."))
