from datetime import date
import json
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from garmin_recovery.wellness import PersonalHealthAdapter
from cycling_engine.metrics import InputError
from training.recovery_audit import audit_recovery
from training.test_garmin_wellness import FakeHealthAPI

DAY = date(2026,12,20)


class RecoveryAuditTests(SimpleTestCase):
    def test_exact_snapshot_window_and_no_values(self):
        client = FakeHealthAPI(DAY)
        r = audit_recovery(PersonalHealthAdapter(client), 1, DAY, consented=True)
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(r["joint_daily_coverage"], {"all_three":28})
        self.assertEqual(r["sources"]["daily"]["retained_usable_days"], 28)
        self.assertEqual(r["sources"]["hrv"]["prior_21_usable_days"], 21)
        self.assertEqual(r["sources"]["sleep"]["recent_7_usable_days"], 7)
        self.assertTrue(r["encrypted_roundtrip_in_memory"])
        self.assertFalse(r["snapshot_persisted"])
        self.assertNotIn("25200", str(r))
        self.assertNotIn("resting_hr_bpm", str(r))
        self.assertNotIn("2026-", str(r))

    def test_partial_and_disallowed_sleep(self):
        class Partial(FakeHealthAPI):
            def _get(self, path, limit):
                raw = json.loads(super()._get(path, limit))
                if path.startswith("/sleep-service/"):
                    raw[-1]["sleepWindowConfirmed"] = False
                return json.dumps(raw).encode()
        client = Partial(DAY, fail="hrv")
        r = audit_recovery(PersonalHealthAdapter(client), 1, DAY, consented=True)
        self.assertEqual(r["sources"]["hrv"]["retained_usable_days"], 0)
        self.assertEqual(r["sources"]["sleep"]["parsed_observed_days"], 28)
        self.assertEqual(r["sources"]["sleep"]["retained_usable_days"], 27)
        self.assertEqual(r["joint_daily_coverage"], {"partial":28})

    def test_consent_before_network(self):
        client = FakeHealthAPI(DAY)
        with self.assertRaises(InputError):
            audit_recovery(PersonalHealthAdapter(client), 1, DAY)
        self.assertFalse(client.calls)

    @override_settings(DEBUG=False)
    def test_command_consent(self):
        with self.assertRaises(CommandError):
            call_command("audit_garmin_recovery", "--as-of", "2026-12-20")
