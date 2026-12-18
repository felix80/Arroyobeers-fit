from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from training.models import HRThresholdRecord
from training.serializers import HRThresholdSerializer

class Command(BaseCommand):
    help="Registra dos umbrales cardíacos de ciclismo confirmados, con fecha de vigencia."
    def add_arguments(self,parser):
        parser.add_argument("username")
        parser.add_argument("date")
        parser.add_argument("vt1_bpm",type=int)
        parser.add_argument("vt2_bpm",type=int)
    def handle(self,*args,**options):
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True)
        except get_user_model().DoesNotExist:
            raise CommandError("Cuenta activa no encontrada.") from None
        serializer=HRThresholdSerializer(data={k:options[k] for k in ("date","vt1_bpm","vt2_bpm")})
        if not serializer.is_valid():
            raise CommandError(str(serializer.errors))
        data=serializer.validated_data
        HRThresholdRecord.objects.update_or_create(user=user,date=data["date"],defaults={"vt1_bpm":data["vt1_bpm"],"vt2_bpm":data["vt2_bpm"]})
        self.stdout.write(self.style.SUCCESS("Umbrales cardíacos registrados."))
