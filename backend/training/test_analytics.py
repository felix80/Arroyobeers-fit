from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Activity,FTPRecord,HRThresholdRecord,Workout

class AnalyticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a=get_user_model().objects.create_user("analytics_a")
        cls.b=get_user_model().objects.create_user("analytics_b")
    def setUp(self):
        self.client=APIClient()
        self.client.force_authenticate(self.a)
        self.today=timezone.localdate()
    def activity(self,offset,**kwargs):
        return Activity.objects.create(**{"user":self.a,"date":self.today-timedelta(days=offset),"title":"training","minutes":60,"distance_km":25,**kwargs})
    def report(self,days=30):
        r=self.client.get("/api/performance/",{"days":days})
        self.assertEqual(r.status_code,200)
        return r.json()["advanced"]
    def test_equal_windows_boundaries_curves_and_privacy(self):
        self.activity(0,power_summary={"samples":5,"best":{"5":250}})
        self.activity(29,power_summary={"samples":5,"best":{"5":275}})
        self.activity(30,power_summary={"samples":5,"best":{"5":300}})
        self.activity(59,power_summary={"samples":5,"best":{"5":200}})
        self.activity(60,power_summary={"samples":5,"best":{"5":900}})
        self.activity(0,user=self.b,power_summary={"samples":5,"best":{"5":1000}})
        d=self.report()
        self.assertEqual(d["current"]["minutes"],120)
        self.assertEqual(d["previous"]["minutes"],120)
        self.assertEqual(d["curve"][0]["watts"],275)
        self.assertEqual(d["curve"][0]["previous_watts"],300)
        self.assertEqual(d["curve"][0]["date"],str(self.today-timedelta(days=29)))
        self.assertIsNone(d["curve"][1]["watts"])
    def test_week_partition_and_sensor_coverage(self):
        FTPRecord.objects.create(user=self.a,date=self.today,watts=200)
        HRThresholdRecord.objects.create(user=self.a,date=self.today,vt1_bpm=130,vt2_bpm=160)
        a=self.activity(0,normalized_power=200,heart_rate_summary={"samples":60,"histogram":{"140":60}})
        self.activity(0,normalized_power=None)
        Workout.objects.create(user=self.a,date=self.today,title="plan",minutes=75,linked_activity=a,actual_minutes=70,completed=True)
        d=self.report()
        self.assertEqual(sum(w["days"] for w in d["weeks"]),30)
        self.assertEqual(sum(w["minutes"] for w in d["weeks"]),120)
        self.assertEqual(sum(w["activities"] for w in d["weeks"]),2)
        self.assertEqual(d["current"]["tss_known"],100)
        self.assertEqual(d["current"]["tss_coverage"],1)
        self.assertEqual(d["current"]["trimp_sampled"],2)
        self.assertEqual(d["current"]["hr_sample_seconds"],60)
        self.assertEqual(d["current"]["matched_minutes"],60)
        self.assertEqual(d["current"]["completion_pct"],100)
        self.assertIsNone(d["weeks"][0]["tss_known"])
        self.assertEqual(d["weeks"][-1]["trimp_sampled"],2)
    def test_no_unknown_load_as_zero_and_year_limit(self):
        self.activity(364)
        self.activity(365,minutes=999)
        d=self.report(365)
        self.assertEqual(d["current"]["minutes"],60)
        self.assertIsNone(d["previous"])
        self.assertIsNone(d["current"]["tss_known"])
        self.assertIsNone(d["current"]["trimp_sampled"])
        self.assertIsNone(d["current"]["completion_pct"])
        self.assertEqual(sum(w["days"] for w in d["weeks"]),365)
    def test_coach_aggregate_no_titles(self):
        self.activity(0,title="PRIVATE GPS TITLE")
        r=self.client.post("/api/coach-context/",{"question":"Evolución"},format="json")
        self.assertEqual(r.status_code,200)
        self.assertIn("advanced_30_days",r.json()["context"])
        self.assertNotIn("PRIVATE GPS TITLE",r.json()["prompt"])
