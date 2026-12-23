from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings
from rest_framework.test import APIClient
from .models import GarminRecoveryConsent
from .garmin_personal import GarminHTTPError
from .garmin_wellness import sync_recovery

class FakeHealthAPI:
    def __init__(self,today,fail=None,callback=None):
        self.days=[str(today-timedelta(days=i)) for i in range(28,0,-1)]
        self.fail=fail;self.callback=callback;self.calls=[]
    def _get(self,path,limit):
        self.calls.append(path)
        if self.callback:
            callback=self.callback;self.callback=None;callback()
        if path.startswith("/sleep-service/"):
            raw=[{"calendarDate":d,"sleepTimeSeconds":25200,"deepSleepSeconds":7200,"sleepWindowConfirmed":True,
                  "private_vendor_field":"do-not-retain"} for d in self.days]
        elif path.startswith("/hrv-service/"):
            if self.fail=="hrv":raise GarminHTTPError(429)
            raw={"hrvSummaries":[{"calendarDate":d,"lastNightAvg":42,"weeklyAvg":44,"status":"balanced"} for d in self.days]}
        elif path.startswith("/usersummary-service/"):
            raw={"data":[{"calendarDate":d,"heartRate":{"restingValue":59,"minValue":45},"averageStressLevel":30} for d in self.days]}
        else:raise AssertionError(path)
        return json.dumps(raw).encode()

@override_settings(DEBUG=False,SECURE_SSL_REDIRECT=False,GARMIN_RECOVERY_ENABLED=True)
class GarminWellnessTests(TestCase):
    def setUp(self):
        # DRF rate limits are process-local, and TestCase reuses user IDs.
        # Isolate requests without changing production throttle settings.
        cache.clear();self.addCleanup(cache.clear)
        self.today=date(2026,12,20)
        self.clock=patch("django.utils.timezone.localdate",return_value=self.today)
        self.clock.start();self.addCleanup(self.clock.stop)
        self.user=get_user_model().objects.create_user("test_rider")
        self.other=get_user_model().objects.create_user("test_other")
        self.client=APIClient();self.client.force_authenticate(self.user)
        self.cfg={"username":self.user.username,"api_key":"synthetic-key-for-unit-tests-only"}
        self.config=patch("training.garmin_wellness.load_config",return_value=self.cfg)
        self.mock_config=self.config.start();self.addCleanup(self.config.stop)
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.key=Path(self.temp.name)/"recovery.key";self.key.write_bytes(b"x"*32);self.key.chmod(0o600)
        self.key_patch=patch("training.garmin_wellness.KEY_PATH",self.key)
        self.key_patch.start();self.addCleanup(self.key_patch.stop)
    def post(self,body):
        return self.client.post("/api/local-coach/",body,format="json")
    def grant(self):
        response=self.post({"action":"grant_recovery","consent":True,"own_account":True})
        self.assertEqual(response.status_code,200);self.assertEqual(response.json()["status"],"waiting_sync")
    def test_no_consent_no_network_and_separate_grant(self):
        fake=FakeHealthAPI(self.today)
        self.assertEqual(sync_recovery(fake,self.user,self.cfg), "not_consented")
        self.assertEqual(fake.calls,[])
        self.assertEqual(self.post({"action":"recovery_status"}).json()["status"],"consent_required")
        self.assertEqual(self.post({"action":"grant_recovery","consent":True,"own_account":False}).status_code,400)
        self.grant();self.assertEqual(fake.calls,[])
        self.assertEqual(GarminRecoveryConsent.objects.count(),1)
    def test_encrypted_daily_observations_and_scope(self):
        self.grant();fake=FakeHealthAPI(self.today)
        self.assertEqual(sync_recovery(fake,self.user,self.cfg),"collected")
        self.assertEqual(len(fake.calls),3)
        self.assertTrue(all("2026-12-19" in p for p in fake.calls))
        self.assertEqual(sync_recovery(fake,self.user,self.cfg),"already_current")
        self.assertEqual(len(fake.calls),3)
        record=GarminRecoveryConsent.objects.get(user=self.user)
        self.assertNotIn(b"sleep_seconds",bytes(record.ciphertext));self.assertNotIn(self.cfg["api_key"],record.credential_binding)
        r=self.post({"action":"recovery_status"}).json()
        self.assertEqual(r["status"],"observations");self.assertEqual(r["end"],"2026-12-19")
        self.assertEqual(r["coverage"],{"sleep":28,"hrv":28,"daily":28})
        self.assertEqual(r["recent"][-1],{"date":"2026-12-19","sleep_seconds":25200,"overnight_hrv_ms":42,"resting_hr_bpm":59})
        self.assertNotIn("do-not-retain",str(r));self.assertNotIn("stress_avg",str(r));self.assertNotIn("recent_hrv_change_pct",str(r))
        self.assertFalse(r["automatic_training_decision"]);self.assertFalse(r["schema_validated"])
        self.client.force_authenticate(self.other)
        r=self.post({"action":"recovery_status"}).json();self.assertEqual(r["status"],"unavailable")
        self.assertNotIn("recent",r)
    def test_partial_endpoint_is_not_zero_or_fabricated(self):
        self.grant();fake=FakeHealthAPI(self.today,fail="hrv")
        self.assertEqual(sync_recovery(fake,self.user,self.cfg),"collected")
        r=self.post({"action":"recovery_status"}).json()
        self.assertEqual(r["sources"]["hrv"],"request_failed")
        self.assertEqual(r["coverage"]["hrv"],0)
        self.assertIsNone(r["recent"][-1]["overnight_hrv_ms"])
        self.assertEqual(r["coverage"]["sleep"],28)
    def test_revocation_and_rotation(self):
        self.grant();fake=FakeHealthAPI(self.today)
        sync_recovery(fake,self.user,self.cfg)
        self.mock_config.return_value={**self.cfg,"api_key":"different-synthetic-key-for-tests"}
        r=self.post({"action":"recovery_status"}).json()
        self.assertEqual(r["status"],"binding_changed");self.assertNotIn("recent",r)
        self.assertEqual(self.post({"action":"grant_recovery","consent":True,"own_account":True}).status_code,400)
        self.assertEqual(self.post({"action":"revoke_recovery","confirm":False}).status_code,400)
        self.assertEqual(self.post({"action":"revoke_recovery","confirm":True}).json()["status"],"revoked")
        self.assertFalse(GarminRecoveryConsent.objects.exists())
    def test_revocation_during_fetch_discards_response(self):
        self.grant()
        fake=FakeHealthAPI(self.today,callback=lambda:self.post({"action":"revoke_recovery","confirm":True}))
        self.assertEqual(sync_recovery(fake,self.user,self.cfg),"revoked_or_changed")
        self.assertFalse(GarminRecoveryConsent.objects.exists())
    def test_corrupted_ciphertext_and_key_permissions(self):
        self.grant();sync_recovery(FakeHealthAPI(self.today),self.user,self.cfg)
        row=GarminRecoveryConsent.objects.get(user=self.user)
        row.ciphertext=b"corrupted";row.save(update_fields=["ciphertext"])
        self.assertEqual(self.post({"action":"recovery_status"}).json()["status"],"invalid_snapshot")
        self.key.chmod(0o644)
        r=self.post({"action":"recovery_status"}).json()
        self.assertEqual(r["status"],"unavailable");self.assertNotIn("recent",r)
    def test_stale_snapshot_and_account_deletion(self):
        from training.garmin_wellness import recovery_status
        self.grant();sync_recovery(FakeHealthAPI(self.today),self.user,self.cfg)
        r=recovery_status(self.user,self.today+timedelta(days=1))
        self.assertEqual(r["status"],"stale_observations")
        self.user.delete();self.assertFalse(GarminRecoveryConsent.objects.exists())
        self.assertFalse(list(self.key.parent.glob("*.anchor")))
    def test_unconfirmed_sleep_and_conflicting_rhr_rejected(self):
        self.grant()
        class Invalid(FakeHealthAPI):
            def _get(self,path,limit):
                raw=json.loads(super()._get(path,limit))
                if path.startswith("/sleep-service/"):raw[-1]["sleepWindowConfirmed"]=False
                if path.startswith("/usersummary-service/"):raw["data"][-1]["restingHeartRate"]=70
                return json.dumps(raw).encode()
        sync_recovery(Invalid(self.today),self.user,self.cfg)
        r=self.post({"action":"recovery_status"}).json()
        self.assertIsNone(r["recent"][-1]["sleep_seconds"])
        self.assertIsNone(r["recent"][-1]["resting_hr_bpm"])
        self.assertEqual(r["coverage"]["sleep"],27)
        self.assertEqual(r["coverage"]["daily"],27)

    @override_settings(GARMIN_RECOVERY_ENABLED=False)
    def test_feature_disabled_by_default_no_access(self):
        fake=FakeHealthAPI(self.today)
        self.assertEqual(sync_recovery(fake,self.user,self.cfg),"disabled")
        self.assertEqual(fake.calls,[])
        self.assertEqual(self.post({"action":"recovery_status"}).json()["status"],"unavailable")
        self.assertEqual(self.post({"action":"grant_recovery","consent":True,"own_account":True}).status_code,400)

    def test_restore_after_revocation_does_not_restore_authorization(self):
        self.grant();sync_recovery(FakeHealthAPI(self.today),self.user,self.cfg)
        old=GarminRecoveryConsent.objects.values().get(user=self.user)
        self.assertEqual(self.post({"action":"revoke_recovery","confirm":True}).status_code,200)
        GarminRecoveryConsent.objects.create(**old)
        self.assertEqual(self.post({"action":"recovery_status"}).json()["status"],"consent_anchor_missing")
        fake=FakeHealthAPI(self.today)
        self.assertEqual(sync_recovery(fake,self.user,self.cfg),"consent_anchor_missing")
        self.assertEqual(fake.calls,[])
        self.assertEqual(self.post({"action":"grant_recovery","consent":True,"own_account":True}).status_code,400)
        self.post({"action":"revoke_recovery","confirm":True})
        self.grant()
        self.assertNotEqual(GarminRecoveryConsent.objects.get(user=self.user).generation,old["generation"])

    def test_daily_review_joins_current_owner_observations_without_decision(self):
        from .models import Activity,Workout,Wellbeing
        self.grant();sync_recovery(FakeHealthAPI(self.today),self.user,self.cfg)
        Activity.objects.create(user=self.user,date=self.today-timedelta(days=1),title="Closed",minutes=60)
        Activity.objects.create(user=self.user,date=self.today,title="Open",minutes=120)
        Activity.objects.create(user=self.other,date=self.today-timedelta(days=1),title="Foreign",minutes=90)
        Workout.objects.create(user=self.user,date=self.today,title="My plan",minutes=45)
        Workout.objects.create(user=self.other,date=self.today,title="Foreign plan",minutes=55)
        Wellbeing.objects.create(user=self.user,date=self.today,sleep=4)
        response=self.post({"action":"daily_joint_review"});r=response.json()
        self.assertEqual(response.status_code,200);self.assertEqual(response["Cache-Control"],"no-store")
        self.assertEqual(r["load"]["7"]["recorded_minutes"],60)
        self.assertEqual(r["wellbeing_today"]["sleep"],4);self.assertIsNone(r["wellbeing_today"]["legs"])
        self.assertEqual(len(r["today_sessions"]),1)
        self.assertEqual(r["recovery"]["coverage"]["hrv"]["recent"],7)
        self.assertFalse(r["recovery"]["coverage"]["hrv"]["comparison_available"])
        self.assertIsNone(r["candidate"]);self.assertFalse(r["automatic_training_decision"])
        self.assertEqual(Workout.objects.count(),2)
        self.assertEqual(self.post({"action":"daily_joint_review","device_context_reviewed":True}).status_code,400)
        self.client.force_authenticate(self.other);r=self.post({"action":"daily_joint_review"}).json()
        self.assertEqual(r["recovery"]["status"],"no_current_snapshot")
        self.assertEqual(r["load"]["7"]["recorded_minutes"],90)
        self.assertIsNone(r["wellbeing_today"]["sleep"])

    def test_daily_review_does_not_use_stale_or_revoked_snapshot(self):
        from .daily_review import daily_review
        self.grant();sync_recovery(FakeHealthAPI(self.today),self.user,self.cfg)
        self.assertEqual(daily_review(self.user,self.today+timedelta(days=1))["recovery"]["status"],"no_current_snapshot")
        self.post({"action":"revoke_recovery","confirm":True})
        self.assertEqual(daily_review(self.user,self.today)["recovery"]["status"],"no_current_snapshot")
