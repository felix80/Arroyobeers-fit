from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.core.management import call_command
from rest_framework.test import APIClient
from training.garmin_queue import GarminQueue, lock
from training.models import Activity


@override_settings(DEBUG=False)
class QueueTests(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.root.chmod(0o700)
        self.user=get_user_model().objects.create_user("cyclist")
        self.other=get_user_model().objects.create_user("other")
        self.client=APIClient()
        self.client.force_authenticate(self.user)
        self.cfg={"username":"cyclist","api_key":"GCDC_fake_key_only_for_test"}
        for target in ("training.garmin_personal.load_config","training.management.commands.sync_garmin_personal.load_config"):
            p=patch(target,return_value=self.cfg)
            p.start()
            self.addCleanup(p.stop)
        p=patch("training.garmin_queue.ROOT",self.root)
        p.start()
        self.addCleanup(p.stop)

    def test_request_claim_progress_and_retry(self):
        self.assertEqual(self.client.get("/api/garmin-history/").json()["status"],"idle")
        response=self.client.post("/api/garmin-history/",{},format="json")
        self.assertEqual(response.status_code,202)
        self.assertEqual(response.json()["status"],"queued")
        self.assertEqual(self.client.post("/api/garmin-history/",{},format="json").json()["status"],"queued")
        queue=GarminQueue()
        with lock(self.root,".garmin-sync.lock"):
            self.assertTrue(queue.claim(self.user.pk))
            self.assertEqual(queue.status(self.user.pk)["status"],"running")
            self.assertEqual(queue.enqueue(self.user.pk)["status"],"running")
            queue.update(self.user.pk,"running",{"imported":3})
        self.assertEqual(queue.status(self.user.pk)["status"],"partial")
        self.assertEqual(queue.enqueue(self.user.pk)["status"],"queued")
        result={"imported":3,"existing":5,"linked":0,"skipped":0}
        with patch("training.management.commands.sync_garmin_personal.sync",return_value=result) as worker, patch("training.management.commands.sync_garmin_personal.record_sync_event"):
            call_command("sync_garmin_personal")
        self.assertIsNone(worker.call_args.args[2]) # no date window
        self.assertEqual(queue.status(self.user.pk)["status"],"completed")
        self.assertFalse(queue.marker.exists())
        self.assertNotIn("api_key",queue.state.read_text())

    def test_other_account_denied(self):
        self.client.post("/api/garmin-history/",{},format="json")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/garmin-history/").json()["status"],"unavailable")
        self.assertEqual(self.client.post("/api/garmin-history/",{},format="json").json()["status"],"unavailable")
        self.assertEqual(GarminQueue().status(self.user.pk)["status"],"queued")

    def test_activity_pagination_is_private(self):
        from datetime import date
        Activity.objects.bulk_create([Activity(user=self.user,title=str(i),date=date(2010,1,1),minutes=30) for i in range(53)])
        Activity.objects.create(user=self.other,title="private",date=date(2026,1,1),minutes=60)
        page=self.client.get("/api/activities/?offset=0").json()
        self.assertEqual(len(page["activities"]),50)
        self.assertEqual(page["next_offset"],50)
        page2=self.client.get("/api/activities/?offset=50").json()
        self.assertEqual(len(page2["activities"]),3)
        self.assertIsNone(page2["next_offset"])
        self.assertNotIn("private",str(page))
