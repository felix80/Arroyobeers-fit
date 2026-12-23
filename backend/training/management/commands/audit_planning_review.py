"""Private read-only audit of weekly planning context. No health values or workouts exported."""
import json
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from training.local_coach import planning_inputs
from training.weekly_review import event_context
from cycling_planner.periodization import observed_closed_weeks,event_cap_hint
from cycling_planner.planner import events,outline


class Command(BaseCommand):
    help="Audita el contexto de planificación existente sin crear sesiones ni consultar Garmin."

    def add_arguments(self,parser):
        parser.add_argument("--username",required=True)
        parser.add_argument("--consent-own-account",action="store_true")

    def handle(self,*args,**options):
        if settings.DEBUG or not options["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True,is_superuser=False)
            if user.username.lower()=="demo":raise ValueError("demo")
            today=timezone.localdate()
            _,planning,_,report,existing=planning_inputs(user,today)
            from datetime import timedelta
            start=today-timedelta(days=today.weekday())+timedelta(days=7)
            season=outline(today,start,events(planning["events"]),6)
            closed=observed_closed_weeks(today,report["native_activities"])
            event=event_context(planning,today)
            result={"version":"0.34.0","closed_observed_weeks":closed,
                    "available_week_minutes":planning["availability"]["weekly_minutes"],
                    "next_week_existing_sessions":len(existing),
                    "next_week_focus":season["weeks"][0]["focus"],
                    "six_week_focuses":[w["focus"] for w in season["weeks"]],
                    "competition_review_required":event is not None,
                    "event_cap_hint_available":event_cap_hint(today,report["native_activities"],planning["availability"],event) is not None if event else False,
                    "calendar_verified":False,"automatic_progression":False,
                    "private_activity_rows_exported":False,"workouts_modified":False,"network_requested":False}
            self.stdout.write(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de planificación no completada.") from None
