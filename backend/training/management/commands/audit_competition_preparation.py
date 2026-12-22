"""Aggregate owner-authorized competition feature audit; no network or data writes."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from training.models import Competition
from training.competition_preparation import current_scenario
from training.local_coach import VERSION
from cycling_competition.route import describe
from cycling_competition.scenario import calculate

class Command(BaseCommand):
    help="Audita preparación personal de competición y controles sintéticos."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--consent-own-account",action="store_true")

    def handle(self,*args,**opt):
        if settings.DEBUG or not opt["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            u=get_user_model().objects.get(username=opt["username"],is_active=True,is_superuser=False)
            if u.username.lower()=="demo":raise ValueError("demo")
            today=timezone.localdate()
            rows=list(Competition.objects.filter(user=u).only("date","discipline","distance_km","elevation_m","route_profile","race_scenario"))
            upcoming=[r for r in rows if r.date>=today]
            route=describe(b'<gpx><trk><trkseg><trkpt lat="42" lon="0"><ele>100</ele></trkpt><trkpt lat="42.001" lon="0"><ele>112</ele></trkpt></trkseg><trkseg><trkpt lat="43" lon="0"><ele>200</ele></trkpt><trkpt lat="43.001" lon="0"><ele>190</ele></trkpt></trkseg></trk></gpx>')
            s=calculate(70,{"speed_kmh":20,"stop_minutes":10,"food_items":None,"start_bottles":None,"refill_stops":None})
            controls=(route["segments"]==2 and route["horizontal_distance_km"]==.222 and route["grade_assessed_m"]==200 and s["calendar_minutes"]==220 and not route["coordinates_returned"])
            if not controls:raise ValueError("synthetic controls")
            self.stdout.write(json.dumps({"version":VERSION,"upcoming_competitions":len(upcoming),
                "upcoming_with_declared_distance":sum(r.distance_km is not None for r in upcoming),
                "upcoming_with_route":sum(bool(r.route_profile) for r in upcoming),
                "current_scenarios":sum(current_scenario(r) is not None for r in upcoming),
                "stale_scenarios":sum(bool(r.race_scenario) and current_scenario(r) is None for r in rows),
                "closed_competitions":sum(r.date<today for r in rows),
                "synthetic_geometry_and_arithmetic_checks":controls,"raw_coordinates_exported":False,
                "time_prediction_validated":False,"nutrition_prescribed":False,"automatic_decision":False,
                "workouts_modified":False,"network_requested":False},indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de competición no completada.") from None
