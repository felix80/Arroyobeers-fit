from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from cycling_engine import InputError
from garmin_recovery.wellness import PersonalHealthAdapter, fetch_recovery
from training.garmin_wellness import _minimal
from training.recovery_context import review_context, audit_consumer
from training.test_garmin_wellness import FakeHealthAPI
from datetime import timedelta

DAY = date(2026,12,20)


class RecoveryContextTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("test_a")
        self.report = _minimal(fetch_recovery(PersonalHealthAdapter(FakeHealthAPI(DAY)),
                                  self.user.pk, self.user.pk, str(DAY-timedelta(days=28)),
                                  str(DAY-timedelta(days=1)), str(DAY), consented=True), DAY)

    def test_explicit_context_only_unlocks_descriptive_comparison(self):
        with patch("training.recovery_context.current_recovery_report", return_value=self.report), patch("training.daily_review.current_recovery_report", return_value=self.report):
            guarded = audit_consumer(self.user, DAY)
            reviewed = audit_consumer(self.user, DAY, comparable_device_context_reviewed=True)
        self.assertEqual(guarded["default_comparison_available"], {"hrv":False,"sleep":False,"daily":False})
        self.assertEqual(reviewed["reviewed_comparison_available"], {"hrv":True,"sleep":True,"daily":True})
        self.assertTrue(reviewed["daily_review_candidate_absent"])
        self.assertTrue(reviewed["daily_review_automatic_decision_disabled"])
        self.assertTrue(reviewed["context_review_blocker_present"])
        self.assertTrue(reviewed["coverage_matches_authorized_snapshot"])
        self.assertNotIn("25200",str(reviewed))

    def test_missing_latest_day_disallows_comparison(self):
        day = str(DAY-timedelta(days=1))
        self.report["days"][day]["hrv"] = {"status":"missing","metrics":None}
        with patch("training.recovery_context.current_recovery_report", return_value=self.report):
            r = review_context(self.user, DAY, comparable_device_context_reviewed=True)
        self.assertFalse(r["coverage"]["hrv"]["comparison_available"])
        self.assertFalse(r["automatic_training_decision"])
        self.assertIsNone(r["metrics"]["hrv"]["change"])

    def test_no_current_data_or_invalid_flag(self):
        with patch("training.recovery_context.current_recovery_report", return_value=None):
            self.assertEqual(review_context(self.user, DAY, comparable_device_context_reviewed=True)["status"], "no_current_snapshot")
            with self.assertRaises(InputError):
                audit_consumer(self.user, DAY)
            with self.assertRaises(InputError):
                review_context(self.user, DAY, comparable_device_context_reviewed="yes")
