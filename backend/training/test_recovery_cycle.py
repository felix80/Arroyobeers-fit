from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TransactionTestCase, SimpleTestCase, override_settings
from training.recovery_cycle import run_cycle
from training.models import GarminRecoveryConsent
from training.test_garmin_wellness import FakeHealthAPI

DAY = date(2026,12,20)


@override_settings(DEBUG=False, GARMIN_RECOVERY_ENABLED=True)
class RecoveryCycleTests(TransactionTestCase):
    def test_isolated_lifecycle_and_restore(self):
        user = get_user_model().objects.create_user("test_rider")
        cfg = {"username":user.username, "api_key":"synthetic-private-key"}
        fake = FakeHealthAPI(DAY)
        with TemporaryDirectory() as root:
            key = Path(root)/"test.key"
            key.write_bytes(b"x"*32)
            key.chmod(0o600)
            with patch("training.garmin_wellness.KEY_PATH", key), patch("training.garmin_wellness.load_config", return_value=cfg), patch("django.utils.timezone.localdate", return_value=DAY):
                r = run_cycle(lambda:fake, user, cfg, DAY)
            self.assertFalse(list(Path(root).glob("*.anchor")))
        self.assertTrue(r["pre_consent_blocked"])
        self.assertTrue(r["encrypted_snapshot_present"])
        self.assertTrue(r["snapshot_readable_after_connection_reopen"])
        self.assertTrue(r["same_day_repeat_no_network"])
        self.assertTrue(r["other_user_isolated"])
        self.assertTrue(r["revoked"])
        self.assertTrue(r["restored_revoked_row_blocked"])
        self.assertEqual(r["coverage"], {"sleep":28,"hrv":28,"daily":28})
        self.assertEqual(len(fake.calls), 3)
        self.assertEqual(GarminRecoveryConsent.objects.count(), 0)
        self.assertNotIn("25200", str(r))


@override_settings(DEBUG=False)
class RecoveryTrialCommandTests(SimpleTestCase):
    def test_consent_required_and_worker_cannot_use_regular_settings(self):
        with self.assertRaises(CommandError):
            call_command("trial_garmin_recovery")
        with self.assertRaises(CommandError):
            call_command("trial_garmin_recovery", "--isolated-worker", "--consent-own-account")
