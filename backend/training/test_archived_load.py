from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from training.archived_load import activity_evidence, exclude_overlaps, summarize, audit_load
from training.models import Activity, ActivitySeries
from training.test_archived_timing import series, START

DAY = date(2026,1,15)


def body(**kwargs):
    s = series(**kwargs)
    return {"series": s, "metadata": {"recorded_config": {
        "configured_ftp_w": {"status": "recorded_candidate", "value": 238},
        "session_threshold_power_w": {"status": "recorded_candidate", "value": 238},
        "configured_hrmax_bpm": {"status": "recorded_candidate", "value": 195},
    }}}


class LoadTests(SimpleTestCase):
    def test_scenario_matched_samples_no_missing_imputation(self):
        r = activity_evidence(body(), DAY, 230, 195)
        self.assertTrue(r["eligible"])
        result = summarize([r], [DAY], DAY, DAY)
        self.assertEqual(result["observed_power_samples"], 3)
        self.assertEqual(result["observed_power_sum_kj_not_total_work"], 0)
        self.assertEqual(result["observed_hr_samples"], 0)
        self.assertEqual(sum(result["matched_power_fixed_counts"].values()), 3)
        self.assertEqual(sum(result["matched_power_recorded_counts"].values()), 3)
        self.assertEqual(result["verified_calendar_days"], 0)
        self.assertIsNone(summarize([], [], DAY, DAY)["observed_power_sum_kj_not_total_work"])

    def test_invalid_timing_and_date_excluded(self):
        r = activity_evidence(body(stop=14), DAY, 238, 195)
        self.assertFalse(r["eligible"])
        s = activity_evidence(body(), date(2026,1,16), 238, 195)
        self.assertFalse(s["eligible"])
        result = summarize([r], [DAY], DAY, DAY)
        self.assertEqual(result["excluded_timing_or_date_activities"], 1)
        self.assertEqual(result["reported_timer_seconds_sum_not_verified"], 10)
        self.assertFalse(result["fixed_power_reference_counts"])

    def test_overlap_excludes_both_and_touching_not_overlap(self):
        a = activity_evidence(body(), DAY, 238, 195)
        b = dict(a, start=START+4, end=START+11)
        c = dict(a, start=START+11, end=START+20)
        exclude_overlaps([a,b,c])
        r = summarize([a,b,c], [DAY]*3, DAY, DAY)
        self.assertEqual(r["excluded_overlap_activities"], 2)
        self.assertEqual(r["qualified_nonoverlapping_activities"], 1)

    def test_conflicting_candidate_not_used(self):
        b = body()
        b["metadata"]["recorded_config"]["session_threshold_power_w"]["value"] = 240
        r = activity_evidence(b, DAY, 238, 195)
        self.assertIsNone(r["recorded_power"])


class LoadDBTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("test_a")
        self.other = get_user_model().objects.create_user("test_b")

    def add(self, user, day, archive=True):
        a = Activity.objects.create(user=user, title="Example", date=day, minutes=1, source="garmin")
        if archive:
            ActivitySeries.objects.create(activity=a, source_digest="x", payload=b"x", stored_bytes=1, plain_bytes=1)
        return a.pk

    def test_scope_closed_days_and_unarchived(self):
        self.add(self.user, DAY)
        self.add(self.user, DAY, archive=False)
        self.add(self.user, date(2026,1,16))
        self.add(self.other, DAY)
        with patch("training.archived_load.read_series", return_value=body()) as read:
            r = audit_load(self.user, b"x"*32, date(2026,1,16), 238, 195)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(r["archived_closed"], 1)
        self.assertEqual(r["windows"]["last_7_closed_days"]["db_activity_rows"], 2)
        self.assertEqual(r["windows"]["last_7_closed_days"]["days_without_db_activity_not_verified_rest"], 6)
        self.assertFalse(r["calendar_confirmed"])
        self.assertIsNone(r["ctl_atl_tsb"])

    @override_settings(DEBUG=False)
    def test_consent_required(self):
        with self.assertRaises(CommandError):
            call_command("audit_archived_load", "--as-of", "2026-01-16",
                         "--ftp-reference", "238", "--hrmax-reference", "195")
