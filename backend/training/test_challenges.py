from datetime import date, timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from garmin_ingest.timing import reconcile
from .models import Activity, ActivitySeries, MemberIdentity, ChallengeActivity, ChallengeParticipant
from .challenge_windows import best_score
from .activity_series import encrypt, aad
from .test_archived_performance import body, DAY


class WindowTests(SimpleTestCase):
    def test_exact_windows_and_missing_samples(self):
        series=body()["series"]
        for row in series["records"]:row["cadence_rpm"]=90
        self.assertEqual(best_score(series,DAY,"pedal_time",60),90)
        self.assertEqual(best_score(series,DAY,"power_time",60),100)
        self.assertIsNone(best_score(series,DAY,"power_time",1210)) # timer boundaries excluded
        series=body(gap=True)["series"]
        self.assertIsNone(best_score(series,DAY,"power_time",1200))
        self.assertIsNone(best_score(body(timing_ok=False)["series"],DAY,"power_time",60))
        self.assertIsNone(best_score(body()["series"],DAY,"pedal_time",60))
        self.assertIsNone(best_score(body()["series"],DAY+timedelta(days=1),"power_time",60))
    def test_no_cross_pause(self):
        s=body()["series"]
        start=s["start_utc_s"]
        s["timer_events"]=[{"timestamp_utc_s":start,"kind":"start"},{"timestamp_utc_s":start+600,"kind":"stop"},
                           {"timestamp_utc_s":start+610,"kind":"start"},{"timestamp_utc_s":start+1210,"kind":"stop"}]
        s["timer_seconds"]=1200
        s["records"]=[r for r in s["records"] if not start+600<=r["timestamp_utc_s"]<start+610]
        s["timer_grid"]=reconcile(s)
        self.assertIsNone(best_score(s,DAY,"power_time",1200))


class ChallengeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.a=get_user_model().objects.create_user("club_a")
        self.b=get_user_model().objects.create_user("club_b")
        self.c=get_user_model().objects.create_user("club_c")
        MemberIdentity.objects.create(user=self.a,nickname="Rayo",avatar=b"private")
        self.client=APIClient()
        self.login(self.a)
        self.today=timezone.localdate()
    def tearDown(self):
        cache.clear()
    def login(self,u):
        t,_=Token.objects.get_or_create(user=u)
        self.client.credentials(HTTP_AUTHORIZATION="Token "+t.key)
    def create(self,metric="distance",duration=None):
        data={"title":"Reto","description":"Voluntario","metric":metric,"duration_s":duration,
              "target":100,"start":str(self.today),"end":str(self.today+timedelta(days=6))}
        r=self.client.post("/api/challenges/",data,format="json",secure=True)
        self.assertEqual(r.status_code,201,r.content)
        return f"/api/challenges/{r.json()['id']}/"
    def action(self,path,act,**kw):
        return self.client.post(path,{"action":act,"confirm":True,**kw},format="json",secure=True)
    def activity(self,u,number,distance=30,**kw):
        return Activity.objects.create(user=u,title=f"private title {number}",date=self.today,minutes=60,
                                       distance_km=distance,source="garmin",garmin_activity_id=str(number),**kw)

    def test_consent_privacy_link_tie_withdrawal(self):
        path=self.create()
        a=self.activity(self.a,1)
        b=self.activity(self.b,2)
        self.assertIsNone(self.client.get(path,secure=True).json()["results"])
        self.assertEqual(self.action(path,"link",activity_id=a.pk).status_code,403)
        self.assertEqual(self.action(path,"join").status_code,200)
        self.assertEqual(self.action(path,"link",activity_id=b.pk).status_code,400)
        self.assertEqual(self.client.get(path+"eligible/",secure=True).json()["activities"][0]["id"],a.pk)
        self.assertEqual(self.action(path,"link",activity_id=a.pk).status_code,200)
        self.assertEqual(self.action(path,"link",activity_id=a.pk).status_code,200)
        self.assertEqual(ChallengeActivity.objects.count(),1)
        self.login(self.b)
        self.assertIsNone(self.client.get(path,secure=True).json()["results"])
        self.action(path,"join")
        result=self.action(path,"link",activity_id=b.pk).json()
        self.assertEqual([x["rank"] for x in result["results"]],[1,1])
        self.assertEqual([x["value"] for x in result["results"]],[30,30])
        self.assertEqual(result["own_shared"][0]["id"],b.pk)
        self.assertNotIn("private title 1",str(result))
        self.assertNotIn("club_a",str(result))
        self.assertNotIn("avatar",str(result))
        self.login(self.c)
        self.assertIsNone(self.client.get(path,secure=True).json()["results"])
        self.assertEqual(self.client.get(path+"eligible/",secure=True).status_code,403)
        self.assertEqual(self.action(path,"cancel").status_code,403)
        self.login(self.a)
        self.assertIsNone(self.action(path,"leave").json()["results"])
        self.assertTrue(Activity.objects.filter(pk=a.pk).exists())
        self.login(self.b)
        result=self.client.get(path,secure=True).json()
        self.assertEqual(len(result["results"]),1)
        self.login(self.a)
        self.assertEqual(self.action(path,"cancel").json()["status"],"cancelled")
        self.assertFalse(ChallengeParticipant.objects.exists())
        self.assertTrue(Activity.objects.filter(pk=b.pk).exists())

    def test_timed_preview_and_archive_bound_best(self):
        self.today=DAY
        with patch("training.challenges.timezone.localdate",return_value=DAY):
            path=self.create("power_time",60)
            self.action(path,"join")
            key=b"x"*32
            for i,watts in ((10,100),(11,140)):
                digest=str(i)*32
                a=self.activity(self.a,i,file_digest=digest)
                data=body()
                data["version"]=1
                data["series"]["fit_sha256"]=digest
                for row in data["series"]["records"]:row["power_w"]=watts
                blob,n=encrypt(data,key,aad(self.a.pk,a.pk,digest))
                ActivitySeries.objects.create(activity=a,source_digest=digest,payload=blob,plain_bytes=n,stored_bytes=len(blob))
                with patch("training.challenge_windows.load_key",return_value=key):
                    preview=self.action(path,"preview",activity_id=a.pk)
                    self.assertEqual(preview.json()["value"],watts)
                    self.assertEqual(ChallengeActivity.objects.count(),i-10)
                    linked=self.action(path,"link",activity_id=a.pk)
                    self.assertEqual(linked.status_code,200,linked.content)
            row=linked.json()["results"][0]
            self.assertEqual(row["value"],140) # best, not sum
            self.assertEqual(row["count"],2)
            ActivitySeries.objects.filter(activity=a).delete()
            self.assertEqual(self.client.get(path,secure=True).json()["results"][0]["value"],100)

    def test_deadline_and_validation(self):
        path=self.create()
        self.action(path,"join")
        a=self.activity(self.a,1)
        with patch("training.challenges.timezone.localdate",return_value=self.today+timedelta(days=14)):
            self.assertEqual(self.action(path,"link",activity_id=a.pk).status_code,409)
            self.assertEqual(self.action(path,"leave").status_code,200)
        self.assertEqual(self.client.get("/api/challenges/").status_code,403)
        bad={"title":"Reto","description":"","metric":"power_time","duration_s":0,"target":100,
             "start":str(self.today),"end":str(self.today)}
        self.assertEqual(self.client.post("/api/challenges/",bad,format="json",secure=True).status_code,400)
        self.assertEqual(self.client.get("/api/challenges/?offset=-1",secure=True).status_code,400)
