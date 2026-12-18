from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from training.models import Activity,FTPRecord,HRThresholdRecord,Workout
from training.metrics import performance
from training.analytics import advanced_analytics

class Command(BaseCommand):
    help="Resumen local del rendimiento, sin iniciar un servidor web."
    def add_arguments(self,parser):
        parser.add_argument("username")
        parser.add_argument("--days",type=int,choices=(30,90,365),default=30)
    def handle(self,*args,**options):
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True)
        except get_user_model().DoesNotExist:
            raise CommandError("Cuenta activa no encontrada.") from None
        today=timezone.localdate()
        days=options["days"]
        activities=list(Activity.objects.filter(user=user,date__range=(today-timezone.timedelta(days=364),today)).order_by("date","id"))
        history=list(FTPRecord.objects.filter(user=user,date__lte=today))
        report=performance(activities,history,today,days)
        advanced=advanced_analytics(activities,history,HRThresholdRecord.objects.filter(user=user,date__lte=today),Workout.objects.filter(user=user,date__range=(today-timezone.timedelta(days=364),today)).select_related("linked_activity"),today,days)
        row=report["summary"]
        self.stdout.write(f"{days} días: {row['activities']} actividades, {row['minutes']} min, {row['distance_km']} km.")
        self.stdout.write(f"TSS: {row['tss_known']} (cobertura {row['tss_coverage']}/{row['activities']}).")
        self.stdout.write(f"Muestras de potencia: {report['power_samples']}; con FTP: {report['classified_samples']}.")
        last=report["trend"][-1]
        self.stdout.write(f"Carga parcial estimada: CTL={last['ctl']}, ATL={last['atl']}, TSB={last['tsb']}.")
        self.stdout.write("Potencia máxima por duración (W): "+", ".join(f"{p['seconds']}s={p['watts']}" for p in report["power_curve"]))
        self.stdout.write(f"Semanas visibles: {len(advanced['weeks'])}; TRIMP muestreado: {advanced['current']['trimp_sampled']}; cobertura FC: {advanced['current']['hr_coverage_percent']}%.")
        before=advanced["previous"]
        if before is not None:
            self.stdout.write(f"Ventana anterior ({before['start']} a {before['end']}): {before['activities']} actividades, {before['minutes']} min, {before['distance_km']} km.")
        else:
            self.stdout.write("Ventana anterior fuera del historial analizado de 365 días.")
