from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from training.activity_series import (SeriesError, backfill, capture, load_key,
                                      prepare_key, read_series)
from training.garmin_personal import sync
from training.models import Activity, ActivitySeries
from training.serializers import ActivitySerializer
from training.test_fit_import import sample_fit
from training.test_garmin_personal import FakeGarmin


class ActivitySeriesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("rider")
        self.other = get_user_model().objects.create_user("other")
        self.raw = sample_fit(records=[0, 100, 200], hr_records=[110, 0, 130])
        self.key = b"x" * 32
        self.a = self.activity(self.user, self.raw, "1")
        self.zone = "Europe/Madrid"

    def activity(self, user, raw, identity):
        return Activity.objects.create(user=user, title="Example", date=date(2026, 1, 15),
                                       minutes=60, source="garmin", garmin_activity_id=identity,
                                       file_digest=sha256(raw).hexdigest())

    def archive(self):
        return capture(self.a, self.user.pk, self.raw, self.key, self.zone)

    def test_roundtrip_owner_scope_idempotence_and_cascade(self):
        self.assertEqual(self.archive(), "inserted")
        self.assertEqual(self.archive(), "existing")
        self.assertEqual(ActivitySeries.objects.count(), 1)
        body = read_series(self.user.pk, self.a.pk, self.key)
        records = body["series"]["records"]
        self.assertEqual([r["power_w"] for r in records], [0, 100, 200])
        self.assertIsNone(records[1].get("hr_bpm"))
        self.assertFalse(body["metadata"]["sensor_attribution_confirmed"])
        self.assertFalse(body["metadata"]["historical_calibration_confirmed"])
        self.assertIsNone(read_series(self.other.pk, self.a.pk, self.key))
        self.assertNotIn("observed_series", ActivitySerializer(self.a).data)
        self.a.delete()
        self.assertFalse(ActivitySeries.objects.exists())

    def test_digest_wrong_owner_and_ciphertext_tamper(self):
        with self.assertRaises(SeriesError):
            capture(self.a, self.other.pk, self.raw, self.key, self.zone)
        with self.assertRaises(SeriesError):
            capture(self.a, self.user.pk, b"wrong", self.key, self.zone)
        self.archive()
        with self.assertRaises(SeriesError):
            read_series(self.user.pk, self.a.pk, b"z"*32)
        row = ActivitySeries.objects.get()
        row.payload = bytes(row.payload[:-1]) + bytes([row.payload[-1] ^ 1])
        row.save(update_fields=["payload"])
        with self.assertRaises(SeriesError):
            read_series(self.user.pk, self.a.pk, self.key)

    def test_backfill_no_redownload_or_cross_owner(self):
        self.activity(self.other, self.raw, "1")
        client = Mock()
        client.download.return_value = self.raw
        r = backfill(client, self.user, self.key, self.zone)
        self.assertEqual(r["inserted"], 1)
        self.assertEqual(r["eligible"], 1)
        self.assertEqual(r["failed"], 0)
        self.assertEqual(client.download.call_count, 1)
        r = backfill(client, self.user, self.key, self.zone)
        self.assertEqual(r["existing"], 1)
        self.assertEqual(client.download.call_count, 1)
        self.assertEqual(Activity.objects.count(), 2)

    def test_key_private_and_no_replacement(self):
        with TemporaryDirectory() as root, patch("training.activity_series.KEY_PATH", Path(root)/"key"):
            key = load_key(create=True)
            self.assertEqual(key, load_key(create=True))
            self.archive()  # Different key; prepare must refuse.
            with self.assertRaises(SeriesError):
                prepare_key(self.user.pk, create=True)
            (Path(root)/"key").unlink()
            with self.assertRaises(FileNotFoundError):
                prepare_key(self.user.pk, create=True)
            self.assertFalse((Path(root)/"key").exists())

    def test_sync_opt_in_one_download_and_no_duplicate(self):
        raw = sample_fit(records=[100, 200])
        client = FakeGarmin([{"activityId": 2}], raw)
        hook = lambda a, r: capture(a, self.user.pk, r, self.key, self.zone)
        r = sync(client, self.user, days=None, series_capture=hook)
        self.assertEqual(r["series_inserted"], 1)
        self.assertEqual(client.downloaded, ["2"])
        r = sync(client, self.user, days=None, series_capture=hook)
        self.assertEqual(r["existing"], 1)
        self.assertEqual(client.downloaded, ["2"])
        self.assertEqual(ActivitySeries.objects.count(), 1)

    def test_archive_failure_does_not_remove_activity(self):
        client = FakeGarmin([{"activityId": 2}], sample_fit(records=[100, 200]))
        r = sync(client, self.user, days=None, series_capture=Mock(side_effect=SeriesError("failure")))
        self.assertEqual(r["imported"], 1)
        self.assertEqual(r["series_failed"], 1)
        self.assertEqual(Activity.objects.count(), 2)

    @override_settings(DEBUG=False)
    def test_commands_require_consent(self):
        with self.assertRaises(CommandError):
            call_command("backfill_activity_series")
        with self.assertRaises(CommandError):
            call_command("sync_garmin_personal", "--capture-series")
