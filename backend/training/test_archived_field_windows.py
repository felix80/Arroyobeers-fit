from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from garmin_ingest.timing import reconcile
from training.archived_field_windows import first_steady_run, first_window, evidence, audit_fields
from training.models import Activity, ActivitySeries
from training.test_archived_performance import body, A
from training.test_archived_timing import START

DAY=date(2026,1,15)


class FieldWindowTests(SimpleTestCase):
    def test_steady_and_variable(self):
        self.assertEqual(first_steady_run([100]*1200),0)
        self.assertIsNone(first_steady_run([80,120]*600))
        self.assertIsNone(first_steady_run([100]*600+[109]*600))
        self.assertEqual(first_steady_run([0]+[100]*1200),1)

    def test_interval_and_missing_sample(self):
        s=body()["series"]
        self.assertEqual(first_window(s),START+1)
        self.assertIsNone(first_window(body(gap=True)["series"]))
        s["timer_events"]=[{"timestamp_utc_s":START,"kind":"start"},{"timestamp_utc_s":START+600,"kind":"stop"},
                           {"timestamp_utc_s":START+610,"kind":"start"},{"timestamp_utc_s":START+1210,"kind":"stop"}]
        s["timer_seconds"]=1200
        s["records"]=[r for r in s["records"] if not START+600<r["timestamp_utc_s"]<START+610]
        s["timer_grid"]=reconcile(s)
        self.assertIsNone(first_window(s))

    def test_no_candidate_without_at_least_two_metadata_candidates(self):
        self.assertIsNone(evidence(body(hr=None),DAY)["offset"])
        self.assertIsNone(evidence(body(power=None),DAY)["offset"])
        self.assertFalse(evidence(body(timing_ok=False),DAY)["eligible"])


class FieldAuditTests(TestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")

    def add(self,user,day,archived=True):
        a=Activity.objects.create(user=user,title="Example",date=day,minutes=1,source="garmin")
        if archived:
            ActivitySeries.objects.create(activity=a,source_digest="x",payload=b"x",plain_bytes=1,stored_bytes=1)

    def test_scope_and_explicit_review_dates(self):
        self.add(self.u,DAY)
        self.add(self.v,DAY)
        self.add(self.u,date(2026,1,16))
        with patch("training.archived_field_windows.read_series",return_value=body()) as read:
            r=audit_fields(self.u,b"x"*32,date(2026,1,16))
            detailed=audit_fields(self.u,b"x"*32,date(2026,1,16),include_review_dates=True)
        self.assertEqual(read.call_count,2)
        self.assertEqual(r["counts"]["steady_window_candidates"],1)
        self.assertNotIn(str(DAY),str(r))
        self.assertNotIn(A,str(detailed))
        self.assertEqual(detailed["candidate_groups"][0]["recent_review_candidates"][0]["session_offset_s"],1)
        self.assertFalse(detailed["drift_measured"])

    def test_multiple_activities_day_no_reference_date(self):
        self.add(self.u,DAY)
        self.add(self.u,DAY,False)
        with patch("training.archived_field_windows.read_series",return_value=body()):
            r=audit_fields(self.u,b"x"*32,date(2026,1,16),include_review_dates=True)
        self.assertEqual(r["candidate_groups"][0]["single_db_activity_dates"],0)
        self.assertNotIn("recent_review_candidates",str(r))

    @override_settings(DEBUG=False)
    def test_consent_required(self):
        with self.assertRaises(CommandError):
            call_command("audit_archived_field_windows","--as-of","2026-01-16")
