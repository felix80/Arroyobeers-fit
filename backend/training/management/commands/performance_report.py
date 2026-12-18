from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.models import Activity,FTPRecord
from training.metrics import performance

class Command(BaseCommand):
    help="Resumen local del rendimiento, sin iniciar un servidor web."
    def add_arguments(self,parser):
        parser.add_argument("username")
    def handle(self,*args,**options):
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True)
        except get_user_model().DoesNotExist:
            raise CommandError("Cuenta activa no encontrada.") from None
        today=timezone.localdate()
        report=performance(Activity.objects.filter(user=user,date__range=(today-timezone.timedelta(days=364),today)),FTPRecord.objects.filter(user=user,date__lte=today),today)
        row=report["summary"]
        self.stdout.write(f"30 días: {row['activities']} actividades, {row['minutes']} min, {row['distance_km']} km.")
        self.stdout.write(f"TSS: {row['tss_known']} (cobertura {row['tss_coverage']}/{row['activities']}).")
        self.stdout.write(f"Muestras de potencia: {report['power_samples']}; con FTP: {report['classified_samples']}.")
        last=report["trend"][-1]
        self.stdout.write(f"Carga parcial estimada: CTL={last['ctl']}, ATL={last['atl']}, TSB={last['tsb']}.")
        self.stdout.write("Potencia máxima por duración (W): "+", ".join(f"{p['seconds']}s={p['watts']}" for p in report["power_curve"]))
