from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Activity, FTPRecord, HRThresholdRecord, Wellbeing


class WellbeingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("wellbeing_a")
        self.other = get_user_model().objects.create_user("wellbeing_b")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.today = timezone.localdate()
        self.url = "/api/wellbeing/"

    def body(self, **kw):
        return {"date": str(self.today), "sleep": 4, "legs": None, "stress": 2, "motivation": 5, **kw}

    def post(self, **kw):
        return self.client.post(self.url, self.body(**kw), format="json")

    def test_upsert_and_delete_are_private(self):
        Wellbeing.objects.create(user=self.other, date=self.today, sleep=1)
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.post(legs=3).json()["records"], [self.body(legs=3)])
        self.assertEqual(Wellbeing.objects.filter(user=self.user).count(), 1)
        self.assertEqual(self.client.get("/api/dashboard/").json()["wellbeing"]["records"], [self.body(legs=3)])
        self.assertEqual(self.client.delete(self.url+"?date="+str(self.today)).json()["records"], [])
        self.assertTrue(Wellbeing.objects.filter(user=self.other).exists())
        Wellbeing.objects.create(user=self.user, date=self.today-timedelta(days=40), legs=2)
        self.assertEqual(self.client.get(self.url).json()["records"], [])
        self.assertEqual(self.client.delete(self.url+"?date=all").status_code, 200)
        self.assertFalse(Wellbeing.objects.filter(user=self.user).exists())
        self.assertTrue(Wellbeing.objects.filter(user=self.other).exists())

    def test_validation(self):
        for body in [
            self.body(sleep=True), self.body(sleep=0), self.body(stress=6),
            self.body(legs="3"), self.body(sleep=None, stress=None, motivation=None),
            self.body(date=str(self.today-timedelta(days=1))), self.body(user=self.other.pk),
        ]:
            self.assertEqual(self.client.post(self.url,body,format="json").status_code,400,body)
        self.assertEqual(self.client.delete(self.url+"?date=bad").status_code,400)
        self.assertEqual(Wellbeing.objects.count(),0)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code,401)

    def test_explicit_coach_export_only_recent_own_diary(self):
        self.post()
        Wellbeing.objects.create(user=self.user,date=self.today-timedelta(days=14),sleep=1)
        Wellbeing.objects.create(user=self.other,date=self.today,legs=2)
        for flag in (None,False,True):
            body={"question":"Revisar mi recuperación"}
            if flag is not None:
                body["include_wellbeing"]=flag
            r=self.client.post("/api/coach-context/",body,format="json")
            self.assertEqual(r.status_code,200)
            result=r.json()["context"]
            if flag:
                self.assertEqual(result["wellbeing"]["records"],[self.body()])
            else:
                self.assertNotIn("wellbeing",result)
        self.assertEqual(self.client.post("/api/coach-context/",{"question":"x","include_wellbeing":"true"},format="json").status_code,400)

    def test_two_windows_and_sensor_coverage(self):
        FTPRecord.objects.create(user=self.user,date=self.today-timedelta(days=20),watts=200)
        HRThresholdRecord.objects.create(user=self.user,date=self.today-timedelta(days=20),vt1_bpm=120,vt2_bpm=150)
        for offset,mins,fields in [
            (0,60,{"normalized_power":200}),
            (6,20,{"heart_rate_summary":{"samples":60,"histogram":{"140":60}}}),
            (7,30,{"normalized_power":100}),
            (13,40,{}),(14,80,{}),
        ]:
            Activity.objects.create(user=self.user,date=self.today-timedelta(days=offset),title="Example",minutes=mins,**fields)
        Activity.objects.create(user=self.other,date=self.today,title="Other",minutes=1000)
        result=self.client.get("/api/dashboard/").json()
        overview=result["overview"]
        self.assertEqual(len(overview["days"]),14)
        self.assertEqual(overview["current"]["minutes"],80)
        self.assertEqual(overview["previous"]["minutes"],70)
        self.assertEqual(overview["current"]["tss_known"],100)
        self.assertEqual(overview["current"]["tss_coverage"],1)
        self.assertEqual(overview["current"]["trimp_sampled"],2)
        self.assertAlmostEqual(overview["current"]["hr_coverage_percent"],1.2)
        self.assertEqual(overview["previous"]["tss_known"],12.5)
        self.assertIsNone(overview["previous"]["trimp_sampled"])
        self.assertEqual(overview["days"][1]["activities"],0)
        self.assertIsNone(overview["days"][1]["tss_known"])
        self.assertEqual(result["week"]["minutes"],80)
