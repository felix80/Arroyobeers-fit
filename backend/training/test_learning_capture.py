from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from django.test import SimpleTestCase
from django.core.management import call_command
from django.core.management.base import CommandError
from cycling_engine import InputError
from cycling_prospective import ObservationArchive
from training.learning_capture import capture_reviewed_load, capture_recovery_candidates
from training.prospective_trial import run_trial

DAY=date(2027,1,1)
NOW=datetime(2027,1,1,9,tzinfo=timezone.utc)
OWNER=SimpleNamespace(pk=17,is_active=True,is_superuser=False,username="synthetic-owner")
CONTEXTS={"sleep":"watch-sleep","hrv":"watch-hrv","daily":"watch-rest"}
GROUP=("duration_minutes","overnight_hrv_ms","load","watch-hrv")


class CaptureTests(SimpleTestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a=ObservationArchive(Path(self.tmp.name)/"archive",b"k"*32,OWNER.pk)
        self.addCleanup(self.a.close)
        self.clock=patch("cycling_prospective.archive.utc_now",return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_explicit_rest_and_unknown_never_imputed(self):
        d=DAY-timedelta(days=1)
        with self.assertRaises(InputError):
            capture_reviewed_load(OWNER,self.a,d,status="rest",value=0,context="load",consented=True)
        with self.assertRaises(InputError):
            capture_reviewed_load(OWNER,self.a,d,status="unknown",value=0,context="load",calendar_reviewed=True,consented=True)
        capture_reviewed_load(OWNER,self.a,d,status="rest",value=0,context="load",calendar_reviewed=True,consented=True)
        with patch("cycling_prospective.archive.utc_now",return_value=NOW+timedelta(days=1)):
            p=self.a.learning_payload(OWNER.pk,str(DAY+timedelta(days=1)),*GROUP,consented=True)
        self.assertEqual(p["loads"][0]["status"],"rest")

    def snapshot(self,value):
        days={str(DAY-timedelta(days=i)):{} for i in range(1,29)}
        days[str(DAY-timedelta(days=1))]["hrv"]={"status":"observed","metrics":{"overnight_hrv_ms":value}}
        return {"as_of":str(DAY),"days":days}

    def capture(self,value):
        with patch("training.learning_capture.timezone.localdate",return_value=DAY),patch("training.learning_capture.current_recovery_report",return_value=self.snapshot(value)):
            return capture_recovery_candidates(OWNER,self.a,contexts=CONTEXTS,consented=True)

    def test_consent_before_recovery_read(self):
        with patch("training.learning_capture.current_recovery_report") as report:
            with self.assertRaises(InputError):
                capture_recovery_candidates(OWNER,self.a,contexts=CONTEXTS)
        report.assert_not_called()

    def test_snapshot_candidate_not_promoted_and_repeat_dedup(self):
        self.assertEqual(self.capture(53)["added"],1)
        self.assertEqual(self.capture(53)["added"],0)
        with patch("cycling_prospective.archive.utc_now",return_value=NOW+timedelta(days=1)):
            p=self.a.learning_payload(OWNER.pk,str(DAY+timedelta(days=1)),*GROUP,consented=True)
        self.assertEqual(p["outcomes"],[])

    def test_changed_observation_requires_new_review(self):
        self.a.append(OWNER.pk,{"kind":"outcome","metric":GROUP[1],"date":str(DAY-timedelta(days=1)),
                      "context":GROUP[3],"status":"observed","value":53,"reviewed":True},consented=True)
        self.assertEqual(self.capture(53)["added"],0)
        self.assertEqual(self.capture(54)["added"],1)
        with patch("cycling_prospective.archive.utc_now",return_value=NOW+timedelta(days=1)):
            p=self.a.learning_payload(OWNER.pk,str(DAY+timedelta(days=1)),*GROUP,consented=True)
        self.assertEqual(p["outcomes"],[])

    def test_missing_authorized_snapshot(self):
        with patch("training.learning_capture.current_recovery_report",return_value=None):
            r=capture_recovery_candidates(OWNER,self.a,contexts=CONTEXTS,consented=True)
        self.assertEqual(r["added"],0)
        self.assertEqual(self.a.scan()[0],[])

    def test_command_requires_synthetic_flag(self):
        with self.assertRaises(CommandError):
            call_command("trial_prospective_learning")

    def test_isolated_trial_real_model(self):
        r=run_trial()
        self.assertEqual(r["genuine_model_forecast_status"],"experimental_forecast")
        self.assertTrue(r["isolated_directory_removed"])
        self.assertFalse(r["automatic_training_decision"])
