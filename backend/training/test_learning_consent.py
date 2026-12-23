from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone
from cycling_engine import InputError
from training.models import ScientificLearningConsent
from training.learning_consent import grant,revoke,record_load,record_recovery,capture_status,read_state,roots


class ConsentTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.settings_context=self.settings(DEBUG=False,SCIENTIFIC_LEARNING_ENABLED=True,
                        SCIENTIFIC_LEARNING_ARCHIVE_ROOT=str(self.root/"archive"),
                        SCIENTIFIC_LEARNING_ANCHOR_ROOT=str(self.root/"anchor"))
        self.settings_context.enable()
        self.addCleanup(self.settings_context.disable)
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")
        self.day=timezone.localdate()-timedelta(days=1)

    def capture(self,user=None):
        return record_load(user or self.u,self.day,status="complete",value=60,context="duration",
                           calendar_reviewed=True)

    def test_feature_disabled_by_default_path(self):
        with self.settings(SCIENTIFIC_LEARNING_ENABLED=False):
            with self.assertRaises(InputError):grant(self.u,explicit_consent=True)

    def test_independent_consent_and_owner(self):
        with self.assertRaises(InputError):self.capture()
        with self.assertRaises(InputError):grant(self.u)
        grant(self.u,explicit_consent=True)
        self.assertEqual(self.capture()["added"],1)
        self.assertEqual(self.capture()["added"],0)
        self.assertEqual(capture_status(self.u)["reviewed_load_days"],1)
        with self.assertRaises(InputError):capture_status(self.v)
        with self.assertRaises(InputError):self.capture(self.v)

    def test_revoke_backup_and_new_generation(self):
        grant(self.u,explicit_consent=True);self.capture()
        old=ScientificLearningConsent.objects.get(user=self.u).generation
        with self.settings(SCIENTIFIC_LEARNING_ENABLED=False):
            revoke(self.u,explicit_confirmation=True)
        ScientificLearningConsent.objects.create(user=self.u,generation=old,scope="prospective-observations-v1")
        with self.assertRaises(InputError):self.capture()
        with self.assertRaises(InputError):grant(self.u,explicit_consent=True)
        revoke(self.u,explicit_confirmation=True)
        grant(self.u,explicit_consent=True)
        self.assertEqual(capture_status(self.u)["revision_events"],0)
        self.assertNotEqual(ScientificLearningConsent.objects.get(user=self.u).generation,old)

    def test_anchor_rollback_or_missing_db_blocks(self):
        grant(self.u,explicit_consent=True);self.capture()
        root,anchor=roots()
        s=read_state(anchor,self.u.pk)
        path=root/str(self.u.pk)/s["generation"]/"prospective.sqlite3"
        path.unlink()
        with self.assertRaises(InputError):capture_status(self.u)
        self.assertFalse(path.exists())

    def test_recovery_consent_not_bypassed(self):
        grant(self.u,explicit_consent=True)
        with patch("training.learning_capture.current_recovery_report",return_value=None) as report:
            r=record_recovery(self.u,contexts={"sleep":"s","hrv":"h","daily":"d"})
        report.assert_called_once()
        self.assertEqual(r["added"],0)
        self.assertEqual(capture_status(self.u)["revision_events"],0)

    def test_insecure_root_rejected(self):
        with self.settings(SCIENTIFIC_LEARNING_ANCHOR_ROOT=str(self.root/"archive"/"nested")):
            with self.assertRaises(InputError):grant(self.u,explicit_consent=True)

    def test_worker_cannot_use_application_db(self):
        with self.assertRaises(CommandError):
            call_command("trial_learning_consent","--synthetic-only","--isolated-worker")
