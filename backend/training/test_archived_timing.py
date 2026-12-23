from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, SimpleTestCase, override_settings
from garmin_ingest.timing import reconcile
from training.archived_timing import inspect_timing, audit
from training.models import Activity, ActivitySeries

START = 1768478400


def series(*, stop=10, timer=10, invalid=False, pause=False, laps=None):
    if pause:
        events = [(0,"start"), (5,"stop"), (7,"start"), (10,"stop")]
        timer = 8
        times = [0,1,3,4,5,7,8,9,10]
    else:
        events = [(0,"start")] if invalid else [(0,"start"), (stop,"stop")]
        times = [0,1,3,4,9,10]
    s = {"start_utc_s": START, "elapsed_seconds": 10, "timer_seconds": timer,
         "timer_verified": not invalid and (stop == timer or pause),
         "timezone": "Europe/Madrid", "local_date": "2026-01-15",
         "timer_events": [{"timestamp_utc_s": START+t,"kind": k} for t,k in events],
         "records": [{"timestamp_utc_s": START+t,"power_w": 0,"hr_bpm": None} for t in times],
         "summary_timing_evidence": {"laps": laps or []}}
    s["timer_grid"] = reconcile(s)
    return s


class TimingUnitTests(SimpleTestCase):
    def test_strict_core_excludes_edges_and_counts_gap(self):
        r = inspect_timing(series())
        self.assertEqual(r["quality"], "qualified_observed_windows")
        self.assertEqual(r["core_seconds"], 8)
        self.assertEqual(r["observed"]["record"], 3)
        self.assertEqual(r["missing"]["record"], 5)
        self.assertEqual(r["observed"]["power_w"], 3)  # zero is observed
        self.assertEqual(r["missing"]["hr_bpm"], 8)
        self.assertEqual(r["longest_record_gap_seconds"], 4)

    def test_paired_runs_never_bridge_pause(self):
        r = inspect_timing(series(pause=True))
        self.assertEqual(r["quality"], "qualified_observed_windows")
        self.assertEqual(r["windows"], 2)
        self.assertEqual(r["core_seconds"], 4)
        self.assertEqual(r["missing"]["record"], 1)

    def test_bad_grid_and_topology(self):
        r = inspect_timing(series(stop=14, timer=10))
        self.assertEqual(r["quality"], "local_candidates_review_only")
        self.assertEqual(r["paired_timer_vs_summary"], "positive_1_to_5s")
        r = inspect_timing(series(invalid=True))
        self.assertEqual(r["quality"], "no_safe_candidates")
        self.assertEqual(r["core_seconds"], 0)

    def test_lap_disagreement_blocks_even_exact_grid(self):
        r = inspect_timing(series(laps=[{"start_time": START, "total_timer_time": 9,
                                        "total_elapsed_time": 10}]))
        self.assertEqual(r["grid_status"], "exact")
        self.assertEqual(r["lap_status"], "summary_disagreement")
        self.assertEqual(r["quality"], "local_candidates_review_only")


class ArchivedTimingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("test_a")
        self.other = get_user_model().objects.create_user("test_b")

    def add(self, user):
        a = Activity.objects.create(user=user, title="Example", date=date(2026,1,15), minutes=1, source="garmin")
        ActivitySeries.objects.create(activity=a, source_digest="x", payload=b"x", stored_bytes=1, plain_bytes=1)
        return a.pk

    def test_audit_scopes_and_downgrades_cached_disagreement(self):
        a, b = self.add(self.user), self.add(self.user)
        self.add(self.other)
        s = series()
        changed = series()
        changed["timer_grid"]["status"] = "review_required"
        by_pk = {a: s, b: changed}
        with patch("training.archived_timing.read_series", side_effect=lambda owner, pk, key: {"series": by_pk[pk]}) as read:
            r = audit(self.user, b"x"*32)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(r["verified"], 2)
        self.assertEqual(r["quality_counts"]["qualified_observed_windows"], 1)
        self.assertEqual(r["quality_counts"]["local_candidates_review_only"], 1)
        self.assertEqual(r["calendar_flags"]["cached_grid_disagreement"], 1)
        self.assertEqual(r["calendar_flags"]["same_start_conflict_activities"], 2)
        self.assertNotIn(str(START), str(r))
        self.assertTrue(r["no_repair_applied"])

    @override_settings(DEBUG=False)
    def test_consent_required(self):
        with self.assertRaises(CommandError):
            call_command("audit_archived_timing")
