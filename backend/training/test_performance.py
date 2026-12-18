from datetime import datetime, timedelta, timezone as utc
from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Activity,FTPRecord,Profile,Event,Workout
from training.power import PowerAccumulator
from training.metrics import activity_metrics
from training.test_garmin_personal import FakeGarmin
from training.test_fit_import import sample_fit
from training.fit_import import decode_activity
from training.garmin_personal import sync
from unittest.mock import patch

class PowerTests(SimpleTestCase):
    def test_constant_zero_gaps_and_pause(self):
        p=PowerAccumulator()
        start=datetime(2026,1,1,tzinfo=utc.utc)
        for i in range(10):
            p.add(start+timedelta(seconds=i),200)
        for i in range(20,25):
            p.add(start+timedelta(seconds=i),0)
        p.timer("stop_all")
        p.add(start+timedelta(seconds=25),900)
        p.timer("start")
        p.add(start+timedelta(seconds=27),None)
        p.add(start+timedelta(seconds=28),250)
        result=p.summary()
        self.assertEqual(result["samples"],16)
        self.assertEqual(result["histogram"],{"0":5,"200":10,"250":1})
        self.assertEqual(result["best"],{"5":200.0})
    def test_window_not_max_instant(self):
        p=PowerAccumulator()
        start=datetime(2026,1,1,tzinfo=utc.utc)
        for i,w in enumerate([500,100,100,100,100,200]):
            p.add(start+timedelta(seconds=i),w)
        self.assertEqual(p.summary()["best"]["5"],180)
    def test_fit_record_parsing(self):
        data=decode_activity(sample_fit(records=[200]*5+[100]*5))
        self.assertEqual(data["power_summary"]["samples"],10)
        self.assertEqual(data["power_summary"]["best"],{"5":200.0})

class PerformanceTests(TestCase):
    def setUp(self):
        self.a=get_user_model().objects.create_user("a")
        self.b=get_user_model().objects.create_user("b")
        self.client=APIClient()
        self.client.force_authenticate(self.a)
        self.today=timezone.localdate()
    def activity(self,**kwargs):
        return Activity.objects.create(**{"user":self.a,"title":"Test","date":self.today,"minutes":60,"normalized_power":200,**kwargs})
    def endpoint(self):
        r=self.client.get("/api/performance/")
        self.assertEqual(r.status_code,200)
        return r.json()
    def test_no_default_ftp(self):
        Profile.objects.create(user=self.a,ftp=200)
        self.activity()
        data=self.endpoint()
        self.assertIsNone(data["summary"]["tss_known"])
        self.assertIsNone(data["trend"][-1]["ctl"])
        self.assertIsNone(data["trend"][-1]["atl"])
    def test_ftp_effective_date_override(self):
        a=self.activity(date=self.today-timedelta(days=1))
        FTPRecord.objects.create(user=self.a,date=self.today,watts=200)
        self.assertIsNone(activity_metrics(a)["tss"])
        FTPRecord.objects.create(user=self.a,date=self.today-timedelta(days=5),watts=250)
        self.assertEqual(activity_metrics(a)["tss"],64)
        a.ftp_at_activity=200
        self.assertEqual(activity_metrics(a)["tss"],100)
    def test_load_known_only_and_start_of_day(self):
        self.activity(date=self.today-timedelta(days=1),ftp_at_activity=200)
        self.activity(normalized_power=None)
        data=self.endpoint()
        self.assertEqual(data["summary"]["tss_known"],100)
        self.assertEqual(data["load"]["sessions_known"],1)
        self.assertAlmostEqual(data["trend"][-2]["ctl"],2.4)
        self.assertAlmostEqual(data["trend"][-2]["atl"],14.3)
        self.assertAlmostEqual(data["trend"][-1]["tsb"],-11.9)
    def test_zones_boundary_and_curve_without_ftp(self):
        self.activity(ftp_at_activity=200,power_summary={"samples":8,"histogram":{"0":1,"110":1,"111":1,"150":1,"181":1,"211":1,"241":1,"301":1},"best":{"5":220}})
        self.activity(power_summary={"samples":5,"histogram":{"100":5},"best":{"5":190}})
        data=self.endpoint()
        self.assertEqual([x["sample_seconds"] for x in data["zones"]],[2,2,0,1,1,1,1])
        self.assertEqual(data["power_samples"],13)
        self.assertEqual(data["classified_samples"],8)
        self.assertEqual(data["power_curve"][0]["watts"],220)
        self.assertIsNone(data["power_curve"][1]["watts"])
    def test_privacy_and_calendar(self):
        self.activity(user=self.b,ftp_at_activity=200)
        FTPRecord.objects.create(user=self.b,date=self.today,watts=300)
        Workout.objects.create(user=self.b,date=self.today,minutes=60,title="Other")
        Workout.objects.create(user=self.a,date=self.today,minutes=60,title="Mine")
        e=Event.objects.create(date=self.today,title="Race")
        e.participants.add(self.a)
        Event.objects.create(date=self.today,title="Not joined")
        d=self.endpoint()
        self.assertEqual(d["summary"]["activities"],0)
        self.assertEqual(d["ftp_history"],[])
        self.assertEqual({x["title"] for x in d["calendar"]},{"Mine","Race"})
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/performance/").status_code,401)
    def test_ftp_endpoint_validation_and_update(self):
        url="/api/ftp-history/"
        for watts in [200,210]:
            self.assertEqual(self.client.post(url,{"date":self.today.isoformat(),"watts":watts},format="json").status_code,200)
        self.assertEqual(FTPRecord.objects.get(user=self.a).watts,210)
        self.assertEqual(self.client.post(url,{"date":self.today.isoformat(),"watts":0},format="json").status_code,400)
        self.assertEqual(self.client.post(url,{"date":(self.today+timedelta(days=1)).isoformat(),"watts":200},format="json").status_code,400)
        self.assertEqual(self.client.get("/api/performance/?days=500").status_code,400)
    def test_backfill_no_duplication(self):
        raw=sample_fit(records=[200]*10)
        c=FakeGarmin([{"activityId":123}],raw)
        values=decode_activity(raw)
        values["power_summary"]=None
        a=Activity.objects.create(user=self.a,**values,garmin_activity_id="123",ftp_at_activity=230)
        with patch("training.garmin_personal.timezone.localdate",side_effect=lambda value=None: a.date if value is None else value.date()):
            self.assertEqual(sync(c,self.a,14,backfill_power=True)["enriched"],1)
            self.assertEqual(sync(c,self.a,14,backfill_power=True)["enriched"],0)
        a.refresh_from_db()
        self.assertEqual(a.power_summary["samples"],10)
        self.assertEqual(a.ftp_at_activity,230)
        self.assertEqual(Activity.objects.count(),1)
        self.assertEqual(c.downloaded,["123"])
