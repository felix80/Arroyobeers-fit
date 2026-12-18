from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from training.models import Activity
from training.heart_rate import user_hr_metrics

class Command(BaseCommand):
    help="Resumen local de pulso y TRIMP muestreado, sin abrir el servidor web."
    def add_arguments(self,parser):
        parser.add_argument("username")
    def handle(self,*args,**options):
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True)
        except get_user_model().DoesNotExist:
            raise CommandError("Cuenta activa no encontrada.") from None
        today=timezone.localdate()
        report=user_hr_metrics(user,Activity.objects.filter(user=user,date__range=(today-timezone.timedelta(days=29),today)),today)
        self.stdout.write(f"30 días: {report['sessions']} sesiones; muestras FC={report['sample_seconds']}; clasificadas={report['classified_seconds']}.")
        self.stdout.write(f"TRIMP muestreado={report['trimp_sampled']}; cobertura clasificada={report['coverage_percent']}%.")
        self.stdout.write("Zonas (segundos de muestras): "+", ".join(f"Z{z['zone']}={z['sample_seconds']}" for z in report["zones"]))
