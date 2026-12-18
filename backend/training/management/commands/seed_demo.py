from datetime import timedelta
import secrets
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.contrib.auth import get_user_model
from django.utils import timezone
from training.models import Profile, Activity, Workout, Event, Reference

class Command(BaseCommand):
    help="Crea datos ficticios para pruebas locales; no usar con datos reales."
    def handle(self,*args,**opts):
        if not settings.DEBUG: raise CommandError("Solo disponible con DEBUG")
        u,created=get_user_model().objects.get_or_create(username="demo")
        if not created: raise CommandError("La cuenta demo ya existe; no se modificó.")
        password=secrets.token_urlsafe(16)
        u.set_password(password); u.save()
        Profile.objects.create(user=u,ftp=230,weekly_hours=8,goals="Mejorar el rendimiento en MTB y carretera",availability="Rodillo 75 min entre semana, jueves descanso")
        today=timezone.localdate()
        for d,t,m,km,p,hr in [(6,"Fondo",120,48,150,136),(4,"Rodillo",60,24,180,145),(2,"Resistencia",75,28,155,135),(0,"Salida suave",45,17,125,122)]:
            Activity.objects.create(user=u,title=t,date=today-timedelta(days=d),minutes=m,distance_km=km,normalized_power=p,ftp_at_activity=230,avg_hr=hr,source="demo")
        Workout.objects.create(user=u,title="Resistencia aeróbica (ejemplo)",date=today+timedelta(days=1),minutes=60,description="Sesión ficticia para probar calendario. No es una prescripción.")
        Event.objects.get_or_create(title="Salida del domingo (demo)",date=today+timedelta(days=5),defaults={"distance_km":60,"notes":"Evento ficticio."})
        for title,url,tags,summary in [
            ("Training Periodization, Intensity Distribution, and Volume in Trained Cyclists","https://pubmed.ncbi.nlm.nih.gov/36640771/","periodización intensidad volumen","Revisión sistemática de siete estudios de ciclistas entrenados: estudia periodización en bloques y tradicional. No permite establecer una única estrategia óptima para todo deportista."),
            ("The effect of training distribution, duration, and volume on VO2max and performance in trained cyclists","https://doi.org/10.1016/j.jsams.2024.12.005","distribución intensidad potencia VO2max","Metaanálisis de intervenciones en ciclistas entrenados. Las modalidades polarizadas y no polarizadas muestran mejoras comparables en promedio; la aplicabilidad individual requiere cautela.")
        ]: Reference.objects.get_or_create(title=title,defaults={"url":url,"tags":tags,"summary":summary,"reviewed":False})
        self.stdout.write(self.style.SUCCESS("Usuario demo: demo\nContraseña aleatoria: "+password))
