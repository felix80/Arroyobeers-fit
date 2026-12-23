from datetime import date
from io import StringIO
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from training.device_audit import alias, inspect, scan, register, DeviceAuditError
from training.models import Activity, ActivitySeries, DeviceCandidateIdentity


A, B, H = "a"*64, "b"*64, "c"*64
DAY = date(2026, 1, 15)


def body(power=(A,), hr=(H,), timing="reconciled_integer_grid", unidentified=0):
    def info(candidates, missing=0):
        status = "multiple_candidates" if len(candidates)>1 else (
            "single_candidate" if len(candidates)==1 and not missing else "ambiguous_or_missing")
        return {"candidates": list(candidates), "status": status, "unidentified_messages": missing}
    return {"series": {"records": [
        {"timestamp_utc_s": 10, "power_w": 0, "hr_bpm": 110},
        {"timestamp_utc_s": 11, "power_w": 200, "hr_bpm": None},
        {"timestamp_utc_s": 12, "power_w": 300, "hr_bpm": 140}],
        "timer_grid": {"status": timing, "intervals": [{"start_utc_s": 10, "end_utc_s": 12}]}},
        "metadata": {"discipline_candidate": "road",
                     "device_candidates": {"power": info(power, unidentified), "hr": info(hr)}}}


class DeviceAuditTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("test_a")
        self.other = User.objects.create_user("test_b")

    def add(self, user, day=DAY):
        a = Activity.objects.create(user=user, title="Example", date=day, minutes=1, source="garmin")
        ActivitySeries.objects.create(activity=a, source_digest="x", payload=b"x", plain_bytes=1, stored_bytes=1)
        return a.pk

    def test_active_boundary_zero_and_missing(self):
        timing, discipline, channels = inspect(body())
        self.assertEqual(channels["power"]["samples"], 3)
        self.assertEqual(channels["power"]["active_samples"], 2)
        self.assertEqual(channels["hr"]["active_samples"], 1)
        self.assertEqual(inspect(body(timing="review_required"))[2]["power"]["active_samples"], 0)

    def test_aggregate_candidates_not_attribution(self):
        pks = [self.add(self.user) for _ in range(3)]
        self.add(self.other)
        bodies = dict(zip(pks, [body(), body(power=(A,B)), body(power=(B,), timing="review_required")]))
        with patch("training.device_audit.read_series", side_effect=lambda owner, pk, key: bodies[pk]) as read:
            report, reviewed = scan(self.user, b"x"*32, review_date=DAY)
        self.assertEqual(read.call_count, 3)
        self.assertEqual(report["verified"], 3)
        self.assertFalse(report["sample_source_confirmed"])
        self.assertFalse(report["cross_sensor_agreement_measured"])
        power = report["channels"]["power"]
        self.assertEqual(power["counts"]["with_channel"], 3)
        self.assertEqual(power["counts"]["with_channel_multiple_candidates"], 1)
        self.assertEqual(power["candidates"][0]["qualified_active_samples_with_candidate"], 2)
        self.assertNotIn("qualified_active_samples_with_candidate", power["candidates"][1])
        self.assertNotIn(A, str(report))
        self.assertIn(alias("power", B), reviewed)

    def test_ambiguous_missing_never_reviewable(self):
        self.add(self.user)
        with patch("training.device_audit.read_series", return_value=body(unidentified=1)):
            report, reviewed = scan(self.user, b"x"*32, review_date=DAY)
        self.assertNotIn(alias("power", A), reviewed)
        self.assertEqual(report["channels"]["power"]["counts"]["ambiguous_or_missing"], 1)

    def test_registry_scope_and_no_overwrite(self):
        name = alias("power", A)
        reviewed = {name: ("power", A)}
        with self.assertRaises(DeviceAuditError):
            register(self.user, {}, name, "Meter", "power_meter", DAY)
        with self.assertRaises(DeviceAuditError):
            register(self.user, reviewed, name, "Meter", "chest", DAY)
        self.assertEqual(register(self.user, reviewed, name, "Meter", "power_meter", DAY), "registered")
        self.assertEqual(register(self.user, reviewed, name, "Meter", "power_meter", DAY), "existing")
        with self.assertRaises(DeviceAuditError):
            register(self.user, reviewed, name, "Other", "power_meter", DAY)
        self.add(self.other)
        with patch("training.device_audit.read_series", return_value=body()):
            report, _ = scan(self.other, b"x"*32)
        self.assertEqual(report["channels"]["power"]["candidates"][0]["identity_status"], "not_reviewed")

    def test_invalid_archive_counted(self):
        self.add(self.user)
        with patch("training.device_audit.read_series", side_effect=ValueError("private")):
            report, _ = scan(self.user, b"x"*32)
        self.assertEqual(report["failed"], 1)
        self.assertEqual(report["verified"], 0)
        self.assertNotIn("private'", str(report))

    @override_settings(DEBUG=False)
    def test_command_consent_and_explicit_registration(self):
        with self.assertRaises(CommandError):
            call_command("audit_archived_devices")
        with self.assertRaises(CommandError):
            call_command("audit_archived_devices", "--consent-own-account", "--identify", alias("power", A))
        self.assertFalse(DeviceCandidateIdentity.objects.exists())
