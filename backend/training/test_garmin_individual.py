from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from . import garmin_individual as jobs, garmin_credentials as vault
from .garmin_personal import PersonalAPI, GarminHTTPError
from .garmin_queue import lock
from .models import Activity
from .test_fit_import import sample_fit


class GarminIndividualIntegration(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"vault";self.root.mkdir(mode=0o700)
        key=Path(tmp.name)/"key";key.write_bytes(os.urandom(32));key.chmod(0o600)
        cfg=self.settings(DEBUG=False,GARMIN_INDIVIDUAL_ENABLED=True,
                           GARMIN_INDIVIDUAL_ROOT=str(self.root),GARMIN_INDIVIDUAL_KEY_FILE=str(key),
                           SECURE_SSL_REDIRECT=False,GARMIN_RECOVERY_ENABLED=True)
        cfg.enable();self.addCleanup(cfg.disable)
        cache.clear();self.addCleanup(cache.clear)
        self.a=get_user_model().objects.create_user("test-individual-a")
        self.b=get_user_model().objects.create_user("test-individual-b")
        self.api=APIClient()
        self.tokens={u.pk:Token.objects.create(user=u) for u in (self.a,self.b)}
        self.as_user(self.a)
        self.key_a="synthetic-personal-"+"a"*32
        self.key_b="synthetic-personal-"+"b"*32
        p=patch.object(PersonalAPI,"authenticate",autospec=True)
        self.auth=p.start();self.addCleanup(p.stop)
        # Actual provider search/download must never run in tests.
        for method in ("search","download"):
            p=patch.object(PersonalAPI,method,autospec=True,side_effect=AssertionError("unexpected network"))
            m=p.start();setattr(self,method,m);self.addCleanup(p.stop)

    def as_user(self,u):
        self.api.credentials(HTTP_AUTHORIZATION="Token "+self.tokens[u.pk].key)

    def connection(self,method="get",data=None,secure=True):
        return getattr(self.api,method)("/api/garmin-connection/",data,format="json",secure=secure)

    def enqueue(self,key=None):
        return self.connection("post",{"operation":"connect","api_key":key or self.key_a,"own_account_confirmed":True})

    def history(self,method="get"):
        return getattr(self.api,method)("/api/garmin-history/",{},format="json",secure=True)

    def test_https_token_consent_and_no_inline_network(self):
        self.assertEqual(self.connection(secure=False).status_code,503)
        self.api.credentials()
        self.assertEqual(self.connection().status_code,401)
        self.as_user(self.a)
        r=self.connection("post",{"operation":"connect","api_key":self.key_a,"own_account_confirmed":False})
        self.assertEqual(r.status_code,400)
        r=self.enqueue()
        self.assertEqual(r.status_code,202)
        self.assertEqual(r.json()["status"],"queued")
        self.assertNotIn(self.key_a,str(r.json()))
        self.assertNotIn(self.key_a.encode(),(self.root/f"{self.a.pk}.job").read_bytes())
        self.auth.assert_not_called()
        self.assertEqual(jobs.run_pending(),{"completed":1})
        r=self.connection().json()
        self.assertEqual(r["status"],"verified")
        self.assertFalse(r["show_key_input"])
        self.assertEqual(r["job"]["status"],"completed")
        self.assertNotIn("candidate",str(r))
        root,key=vault.storage()
        self.assertIsNone(jobs.read_job(root,key,self.a.pk)["candidate"])
        self.auth.assert_called_once()

    def test_two_accounts_real_import_pipeline_with_fake_provider(self):
        self.enqueue();self.as_user(self.b);self.enqueue(self.key_b)
        self.assertEqual(jobs.run_pending(),{"completed":2})
        self.assertEqual(self.history("post").status_code,202)
        self.as_user(self.a)
        self.assertEqual(self.history("post").status_code,202)
        self.assertEqual(self.history("post").json()["status"],"queued")
        # Identical provider activity id across separate account fixtures; key
        # and exact title demonstrate the correct caller-to-worker mapping.
        def search(client,start,end,offset,limit):
            return [] if offset else [{"activityId":123,"activityName":
                    "Actividad A" if client.key==self.key_a else "Actividad B"}]
        self.search.side_effect=search
        self.download.side_effect=lambda client,identity:sample_fit()
        self.assertEqual(jobs.run_pending(),{"completed":2})
        self.assertEqual(Activity.objects.get(user=self.a).title,"Actividad A")
        self.assertEqual(Activity.objects.get(user=self.b).title,"Actividad B")
        self.assertEqual(self.history().json()["counts"]["imported"],1)
        self.as_user(self.b)
        self.assertEqual(self.history().json()["counts"]["imported"],1)
        self.assertEqual(self.history("post").status_code,202)
        self.assertEqual(jobs.run_pending(),{"completed":1})
        self.assertEqual(self.history().json()["counts"]["existing"],1)
        self.assertEqual(Activity.objects.count(),2)

    def test_no_legacy_fallback_even_if_config_available(self):
        with patch("training.garmin_personal.load_config") as legacy,patch("training.garmin_wellness.load_config") as wellness:
            self.assertEqual(self.history("post").status_code,409)
            from .garmin_wellness import _context
            self.assertIsNone(_context(self.a))
            with self.assertRaises(CommandError):call_command("sync_garmin_personal")
            legacy.assert_not_called();wellness.assert_not_called()
        self.auth.assert_not_called()

    def test_pending_disconnect_and_running_busy(self):
        self.enqueue()
        r=self.connection("delete",{"confirm":True})
        self.assertEqual(r.status_code,200)
        self.assertEqual(jobs.run_pending(),{})
        self.auth.assert_not_called()
        self.assertEqual(self.connection().json()["status"],"not_connected")
        self.assertEqual(self.connection().json()["job"]["status"],"cancelled")
        with lock(self.root,f"{self.a.pk}.lock"):
            self.assertEqual(self.connection("delete",{"confirm":True}).status_code,202)
            self.assertEqual(self.connection().json()["status"],"disconnect_pending")
        self.assertEqual(jobs.run_pending(),{"cancelled":1})
        self.as_user(self.b)
        self.assertEqual(self.connection().json()["status"],"not_connected")

    def test_retry_or_rejection_preserve_existing(self):
        self.enqueue();jobs.run_pending()
        self.assertEqual(self.enqueue(self.key_b).status_code,409)
        with patch("training.garmin_individual.timezone.now",return_value=timezone.now()+timedelta(seconds=31)):
            self.assertEqual(self.enqueue(self.key_b).status_code,202)
            self.auth.side_effect=GarminHTTPError(401)
            self.assertEqual(jobs.run_pending(),{"rejected":1})
        r=self.connection().json()
        self.assertEqual(r["status"],"verified")
        self.assertEqual(r["job"]["status"],"rejected")
        self.assertFalse(r["show_key_input"])

    def test_duplicate_key_cannot_be_linked(self):
        self.enqueue();self.as_user(self.b);self.enqueue()
        self.assertEqual(jobs.run_pending(),{"completed":1,"unavailable":1})
        self.assertEqual(self.connection().json()["status"],"not_connected")
        self.auth.assert_called_once()

    def test_abandoned_and_expired_jobs_do_not_contact_provider(self):
        self.enqueue()
        root,key=vault.storage()
        j=jobs.read_job(root,key,self.a.pk)
        jobs.finish(root,key,self.a.pk,j,"running")
        self.assertEqual(self.connection().json()["job"]["status"],"partial")
        with patch("training.garmin_individual.timezone.now",return_value=timezone.now()+timedelta(seconds=31)):
            self.enqueue()
        with patch("training.garmin_individual.timezone.now",return_value=timezone.now()+timedelta(hours=2)):
            self.assertEqual(jobs.run_pending(),{"cancelled":1})
        self.auth.assert_not_called()
        self.assertIsNone(jobs.read_job(root,key,self.a.pk)["candidate"])

    def test_generation_changes_cancel_old_job(self):
        self.enqueue();jobs.run_pending()
        self.history("post")
        vault.connect(self.a,self.key_b,own_account_confirmed=True)
        self.auth.reset_mock()
        self.assertEqual(jobs.run_pending(),{"partial":1})
        self.auth.assert_not_called()
        self.search.assert_not_called()

    def test_inactive_account_and_disabled_worker(self):
        self.enqueue()
        self.a.is_active=False;self.a.save(update_fields=["is_active"])
        self.assertEqual(jobs.run_pending(),{"cancelled":1})
        self.auth.assert_not_called()
        with self.settings(GARMIN_INDIVIDUAL_ENABLED=False):
            with self.assertRaises(CommandError):call_command("sync_garmin_individual")

    def test_job_status_has_no_other_owner_fields(self):
        self.enqueue();self.as_user(self.b)
        self.assertEqual(self.connection().json()["job"],{"status":"idle"})
        self.assertEqual(self.history().json(),{"status":"idle"})
        with patch("training.garmin_individual.RUN_SECONDS",0):
            jobs.run_pending()
            self.as_user(self.a);self.history("post")
            self.assertEqual(jobs.run_pending(),{"partial":1})
        self.search.assert_not_called()

    def test_sync_auth_rejection_then_recheck(self):
        self.enqueue();jobs.run_pending()
        self.history("post")
        self.auth.side_effect=GarminHTTPError(401)
        self.assertEqual(jobs.run_pending(),{"partial":1})
        self.assertEqual(self.connection().json()["status"],"rejected")
        self.assertTrue(self.connection().json()["show_key_input"])
        self.assertEqual(self.history("post").status_code,409)
        self.auth.side_effect=None
        self.assertEqual(self.connection("post",{"operation":"recheck"}).status_code,202)
        self.assertEqual(jobs.run_pending(),{"completed":1})
        self.assertEqual(self.connection().json()["status"],"verified")
        self.search.assert_not_called()

    def test_disconnect_during_download_stops_before_import(self):
        self.enqueue();jobs.run_pending()
        self.history("post")
        self.search.side_effect=lambda *args: [{"activityId":123}]
        def download(*args):
            r=self.connection("delete",{"confirm":True})
            self.assertEqual(r.status_code,202)
            self.assertEqual(self.connection().json()["status"],"disconnect_pending")
            return sample_fit()
        self.download.side_effect=download
        self.assertEqual(jobs.run_pending(),{"cancelled":1})
        self.assertEqual(Activity.objects.count(),0)
        self.assertEqual(self.connection().json()["status"],"not_connected")
        self.assertFalse((self.root/f"{self.a.pk}.cancel").exists())
        self.download.assert_called_once()

    def test_cooperative_batch_requeues_at_tail_and_deduplicates(self):
        self.enqueue();self.as_user(self.b);self.enqueue(self.key_b);jobs.run_pending()
        self.as_user(self.a);self.history("post")
        self.as_user(self.b);self.history("post")
        def search(client,start,end,offset,limit):
            return [{"activityId":i} for i in range(1,4)][offset:offset+limit]
        self.search.side_effect=search
        self.download.side_effect=lambda c,i:sample_fit(seconds=3600+int(i))
        with patch("training.garmin_individual.DOWNLOADS_PER_TURN",2):
            self.assertEqual(jobs.run_pending(1),{"queued":1})
            self.assertEqual(Activity.objects.filter(user=self.a).count(),2)
            self.assertEqual(jobs.run_pending(1),{"queued":1})
            self.assertEqual(Activity.objects.filter(user=self.b).count(),2)
            self.assertEqual(jobs.run_pending(1),{"completed":1})
            self.assertEqual(jobs.run_pending(1),{"completed":1})
        self.assertEqual(Activity.objects.count(),6)
        self.assertEqual(self.download.call_count,6)

    def test_bad_fit_does_not_spin_automatically(self):
        self.enqueue();jobs.run_pending();self.history("post")
        self.search.side_effect=lambda c,s,e,o,l:[{"activityId":1},{"activityId":2}][o:o+l]
        self.download.side_effect=lambda *args:b"not-a-fit"
        with patch("training.garmin_individual.DOWNLOADS_PER_TURN",1):
            self.assertEqual(jobs.run_pending(),{"partial":1})
        self.assertEqual(jobs.run_pending(),{})
        self.assertEqual(Activity.objects.count(),0)

    def test_disconnect_during_verification_removes_candidate(self):
        self.enqueue()
        def verify(*args):
            self.assertEqual(self.connection("delete",{"confirm":True}).status_code,202)
        self.auth.side_effect=verify
        self.assertEqual(jobs.run_pending(),{"cancelled":1})
        self.assertEqual(self.connection().json()["status"],"not_connected")
        self.assertFalse((self.root/f"{self.a.pk}.vault").exists())

    def test_isolated_benchmark_worker_refuses_real_settings(self):
        with self.assertRaises(CommandError):
            call_command("trial_garmin_individual","--synthetic-only","--isolated-worker")
