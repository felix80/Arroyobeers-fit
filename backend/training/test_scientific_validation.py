from datetime import timedelta
from io import StringIO
import json
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from cycling_validation.controls import run
from training.models import Activity, Workout, ActivitySeries
from training.management.commands.audit_scientific_validation import readiness

class ScientificValidationTests(TestCase):
    def test_independent_controls(self):
        r=run()
        self.assertEqual(r["synthetic_case_count"],16)
        self.assertFalse(r["physiological_validation"])
        self.assertFalse(r["automatic_training_decision"])
        cases=r["synthetic_cases"]
        self.assertTrue(all(not c["estimate_available"] for c in cases if c["scenario"]=="regime_change"))
        self.assertTrue(any(c["estimate_available"] for c in cases if c["scenario"]=="signal"))
    def test_readiness_own_closed_non_demo_and_no_writes(self):
        today=timezone.localdate()
        u=get_user_model().objects.create_user("validation_owner")
        foreign=get_user_model().objects.create_user("validation_other")
        a=Activity.objects.create(user=u,title="private own ride",date=today-timedelta(days=1),minutes=40,
                                  file_digest="a"*64,source="garmin")
        Activity.objects.create(user=foreign,title="private foreign ride",date=a.date,minutes=20)
        Activity.objects.create(user=u,title="demo",date=a.date,minutes=20,source="demo")
        Activity.objects.create(user=u,title="today",date=today,minutes=20)
        ActivitySeries.objects.create(activity=a,source_digest="a"*64,payload=b"opaque",plain_bytes=1,stored_bytes=6)
        Workout.objects.create(user=u,title="private ride",date=a.date,minutes=40,linked_activity=a,completed=True,rpe=0,actual_minutes=40)
        r=readiness(u,today)
        self.assertEqual(r["closed_activity_rows"],1)
        self.assertEqual(r["matching_archive_metadata_rows"],1)
        self.assertEqual(r["last_28_closed_days_with_activity"],1)
        self.assertEqual(r["last_28_days_without_record_not_verified_rest"],27)
        self.assertEqual(r["linked_completed_workouts_with_reported_rpe_and_duration"],1)
        self.assertEqual(readiness(foreign,today)["archived_rows"],0)
        self.assertEqual(Activity.objects.count(),4)
        self.assertEqual(ActivitySeries.objects.count(),1)
        self.assertNotIn("private",json.dumps(r))
    @override_settings(DEBUG=False)
    def test_command_auth_and_aggregate_output(self):
        get_user_model().objects.create_user("validation_owner")
        with self.assertRaises(CommandError):
            call_command("audit_scientific_validation",username="validation_owner",stdout=StringIO())
        out=StringIO()
        with patch("training.management.commands.audit_scientific_validation.run",return_value={
                "synthetic_cases":[],"synthetic_only":True}):
            call_command("audit_scientific_validation",username="validation_owner",consent_own_account=True,stdout=out)
        r=json.loads(out.getvalue())
        self.assertFalse(r["data_modified"])
        self.assertFalse(r["network_requested"])
        self.assertFalse(r["real_model_fitted"])
        self.assertNotIn("validation_owner",out.getvalue())
