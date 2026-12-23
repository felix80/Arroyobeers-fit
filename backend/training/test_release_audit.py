"""Cross-account, obsolete-route and diagnostic regression checks for 0.90."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from training import infrastructure, garmin_credentials
from training.models import Activity, Workout, Event, Competition, SeasonBlock, CoachNote


@override_settings(PUBLIC_API_ONLY=True, ALLOWED_HOSTS=["testserver"])
class ReleaseAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        User=get_user_model()
        self.me=User.objects.create_user(username="synthetic-release-a")
        self.other=User.objects.create_user(username="synthetic-release-b")
        self.client=APIClient()
        self.token=Token.objects.create(user=self.me)

    def tearDown(self):
        cache.clear()

    def authorize(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token "+self.token.key)

    def test_private_entrypoints_require_authentication(self):
        for path in (
            "dashboard/", "profile/", "activities/?offset=0", "workouts/",
            "season-blocks/", "competitions/", "events/", "references/",
            "wellbeing/", "calendar/?start=2026-01-01&end=2026-01-07",
            "performance/?days=30", "ftp-history/", "hr-thresholds/",
            "local-coach/", "garmin-history/", "garmin-connection/",
            "garmin-preferences/", "garmin-recovery/", "member-profile/", "challenges/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get("/api/"+path,secure=True).status_code,401)

    def test_retired_coach_routes_hidden_even_with_token_and_format_suffix(self):
        note=CoachNote.objects.create(user=self.me,task="review",summary="Synthetic")
        self.authorize()
        for path in (
            "coach-notes", "coach-notes/", "coach-notes.json",
            "coach-notes.json/", f"coach-notes/{note.pk}.json",
            "coach-context", "coach-context/", "coach-plan", "coach-plan/",
        ):
            with self.subTest(path=path):
                for response in (
                    self.client.get("/api/"+path,secure=True),
                    self.client.post("/api/"+path,{"task":"review","summary":"Synthetic"},
                                     format="json",secure=True),
                ):
                    self.assertEqual(response.status_code,404)
                    self.assertEqual(response["Cache-Control"],"no-store")
        self.assertEqual(CoachNote.objects.count(),1)

    def test_other_account_objects_cannot_be_read_modified_or_deleted(self):
        today=timezone.localdate()
        common={"user":self.other,"title":"Other synthetic record"}
        objects=[
            ("activities",Activity.objects.create(date=today,minutes=30,**common)),
            ("workouts",Workout.objects.create(date=today,minutes=30,**common)),
            ("competitions",Competition.objects.create(date=today,discipline="mtb",**common)),
            ("season-blocks",SeasonBlock.objects.create(start=today,end=today,focus="base",**common)),
        ]
        self.authorize()
        for path,row in objects:
            with self.subTest(path=path):
                url=f"/api/{path}/{row.pk}/"
                self.assertEqual(self.client.get(url,secure=True).status_code,404)
                self.assertEqual(self.client.patch(url,{"title":"Changed"},format="json",secure=True).status_code,404)
                self.assertEqual(self.client.delete(url,secure=True).status_code,404)
                row.refresh_from_db()
                self.assertEqual(row.title,common["title"])
                self.assertEqual(row.user_id,self.other.pk)
        workout=objects[1][1]
        self.assertEqual(self.client.get(f"/api/workouts/{workout.pk}/fit/",secure=True).status_code,404)
        self.assertEqual(self.client.get(f"/api/workouts/{workout.pk}/link-candidates/",secure=True).status_code,404)

    def test_event_attendance_malformed_body_does_not_change_membership(self):
        event=Event.objects.create(title="Synthetic event",date=timezone.localdate())
        self.authorize()
        url=f"/api/events/{event.pk}/attendance/"
        for body in ([],["joined"],{"joined":"true"},{"joined":1},{}):
            with self.subTest(body=body):
                self.assertEqual(self.client.post(url,body,format="json",secure=True).status_code,400)
                self.assertFalse(event.participants.exists())
        self.assertEqual(self.client.post(url,{"joined":True},format="json",secure=True).status_code,200)
        self.assertTrue(event.participants.filter(pk=self.me.pk).exists())


class QueueDiagnosticTests(SimpleTestCase):
    @override_settings(GARMIN_INDIVIDUAL_ENABLED=False)
    def test_disabled_does_not_open_vault(self):
        with patch("training.infrastructure.vault.storage") as storage:
            self.assertEqual(infrastructure.garmin_queue_report(),{
                "available":False,"enabled_in_this_process":False,"diagnostic_state":"disabled"})
            storage.assert_not_called()

    @override_settings(GARMIN_INDIVIDUAL_ENABLED=True)
    def test_storage_and_read_failure_are_distinct_and_redacted(self):
        with patch("training.infrastructure.vault.storage",side_effect=garmin_credentials.CredentialError("SECRET")):
            result=infrastructure.garmin_queue_report()
            self.assertEqual(result,{"available":False,"enabled_in_this_process":True,
                                     "diagnostic_state":"storage_unavailable"})
        with patch("training.infrastructure.vault.storage",return_value=("private-root",b"secret")), \
             patch("training.infrastructure.queue_snapshot",side_effect=OSError("SECRET")):
            self.assertEqual(infrastructure.garmin_queue_report(),{"available":False,
                "enabled_in_this_process":True,"diagnostic_state":"queue_read_failed"})

    @override_settings(GARMIN_INDIVIDUAL_ENABLED=True)
    def test_ready_only_returns_aggregate_counts(self):
        with patch("training.infrastructure.vault.storage",return_value=("private-root",b"secret")), \
             patch("training.infrastructure.queue_snapshot",return_value={"queued":2}) as snapshot:
            self.assertEqual(infrastructure.garmin_queue_report(),{"available":True,
                "enabled_in_this_process":True,"diagnostic_state":"ready","counts":{"queued":2}})
            snapshot.assert_called_once_with("private-root",b"secret")
