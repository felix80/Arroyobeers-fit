from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from training.models import Activity, ActivitySeries
from training.learning_audit import audit_learning, synthetic_controls

DAY=date(2026,1,15)


class LearningAuditTests(TestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")

    def add(self,user,day,archived=True):
        a=Activity.objects.create(user=user,title="Example",date=day,minutes=1,source="garmin",file_digest=str(day))
        if archived:
            s=ActivitySeries.objects.create(activity=a,source_digest=str(day),payload=b"x",plain_bytes=1,stored_bytes=1)
            ActivitySeries.objects.filter(pk=s.pk).update(captured_at=datetime.combine(day+timedelta(days=1),datetime.min.time(),tzinfo=timezone.utc))

    def test_owner_scope_and_no_faked_calendar_or_time(self):
        for i in range(1,29):
            self.add(self.u,DAY-timedelta(days=i))
        self.add(self.v,DAY-timedelta(days=100))
        with patch("training.learning_audit.current_recovery_report",return_value=None) as recovery, patch("training.learning_audit.synthetic_controls",return_value={}):
            r=audit_learning(self.u,DAY)
        recovery.assert_called_once_with(self.u,DAY)
        self.assertEqual(r["activity_metadata"]["recorded_days"],28)
        self.assertEqual(r["potential_28_day_origins"]["all_days_have_recorded_and_archived_activity"],1)
        self.assertEqual(r["potential_28_day_origins"]["also_meet_conservative_capture_date"],0)
        self.assertEqual(r["potential_28_day_origins"]["verified_load_origins"],0)
        self.assertFalse(r["real_model_fitted"])
        self.assertFalse(r["learning_update"])

    def test_no_recovery_private_values(self):
        h={"days":{str(DAY-timedelta(days=1)):{"hrv":{"status":"observed","metrics":{"overnight_hrv_ms":57.1234}}}}}
        with patch("training.learning_audit.current_recovery_report",return_value=h), patch("training.learning_audit.synthetic_controls",return_value={}):
            r=audit_learning(self.u,DAY)
        self.assertEqual(r["recovery"]["usable_days_in_current_snapshot"]["hrv"],1)
        self.assertNotIn("57.1234",str(r))
        self.assertFalse(r["recovery"]["point_in_time_outcome_archive_available"])

    @override_settings(DEBUG=False)
    def test_consent_required(self):
        with self.assertRaises(CommandError):
            call_command("audit_individual_learning","--as-of","2026-01-15")

    def test_actual_synthetic_controls(self):
        r=synthetic_controls()
        self.assertTrue(r["checks"]["signal"]["estimate_available"])
        self.assertTrue(r["historical_reconstruction_estimate_blocked"])
