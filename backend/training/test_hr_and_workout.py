from datetime import datetime,timedelta,timezone as utc
from io import BytesIO
from unittest.mock import patch
import fitdecode
from django.contrib.auth import get_user_model
from django.test import TestCase,SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.fit_import import decode_activity
from training.heart_rate import HeartRateAccumulator
from training.models import Activity,Workout,HRThresholdRecord
from training.test_fit_import import sample_fit
from training.test_garmin_personal import FakeGarmin
from training.garmin_personal import sync

def steps():
    return [{"seconds":60,"target":"open","low":None,"high":None,"intensity":"warmup"},
            {"seconds":120,"target":"power","low":160,"high":180,"intensity":"active"},
            {"seconds":120,"target":"heart_rate","low":135,"high":155,"intensity":"active"},
            {"seconds":60,"target":"open","low":None,"high":None,"intensity":"cooldown"}]

class HRTests(SimpleTestCase):
    def test_hr_record_and_missing(self):
        result=decode_activity(sample_fit(hr_records=[120,130,0,255,140],power=False))
        self.assertEqual(result["heart_rate_summary"],{"version":1,"histogram":{"120":1,"130":1,"140":1},"samples":3})
        self.assertEqual(result["power_summary"]["samples"],0)
    def test_hr_pause_duplicates_and_gaps(self):
        p=HeartRateAccumulator()
        start=datetime(2026,1,1,tzinfo=utc.utc)
        p.add(start,120);p.add(start,130)
        p.add(start+timedelta(seconds=10),140)
        p.timer("stop_all")
        p.add(start+timedelta(seconds=11),150)
        p.timer("start")
        p.add(start+timedelta(seconds=20),160)
        self.assertEqual(p.summary()["samples"],3)

class IntegrationTests(TestCase):
    def setUp(self):
        self.a=get_user_model().objects.create_user("a")
        self.b=get_user_model().objects.create_user("b")
        self.today=timezone.localdate()
        self.client=APIClient()
        self.client.force_authenticate(self.a)
    def test_hr_zones_trimp_partial_scope(self):
        Activity.objects.create(user=self.a,date=self.today,title="HR",minutes=10,duration_seconds=600,
            heart_rate_summary={"version":1,"histogram":{"119":60,"120":60,"149":60,"150":60},"samples":240})
        Activity.objects.create(user=self.b,date=self.today,title="private",minutes=10,heart_rate_summary={"histogram":{"150":600},"samples":600})
        url="/api/hr-thresholds/"
        self.assertEqual(self.client.post(url,{"date":self.today.isoformat(),"vt1_bpm":150,"vt2_bpm":120},format="json").status_code,400)
        r=self.client.get("/api/performance/").json()["heart_rate"]
        self.assertIsNone(r["trimp_sampled"])
        self.assertEqual(self.client.post(url,{"date":self.today.isoformat(),"vt1_bpm":120,"vt2_bpm":150},format="json").status_code,200)
        d=self.client.get("/api/performance/").json()
        r=d["heart_rate"]
        self.assertEqual([x["sample_seconds"] for x in r["zones"]],[60,120,60])
        self.assertEqual(r["trimp_sampled"],8)
        self.assertEqual(r["coverage_percent"],40)
        self.assertIsNone(d["summary"]["tss_known"])
        self.assertEqual(r["sessions"],1)
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(url).json(),[])
    def test_past_activity_not_using_future_threshold(self):
        Activity.objects.create(user=self.a,date=self.today-timedelta(days=1),title="HR",minutes=10,heart_rate_summary={"histogram":{"150":600},"samples":600})
        HRThresholdRecord.objects.create(user=self.a,date=self.today,vt1_bpm=120,vt2_bpm=150)
        self.assertIsNone(self.client.get("/api/performance/").json()["heart_rate"]["trimp_sampled"])
    def test_backfill_hr_preserves_power_and_ftp(self):
        raw=sample_fit(records=[200]*5,hr_records=[150]*5)
        values=decode_activity(raw)
        values["heart_rate_summary"]=None
        a=Activity.objects.create(user=self.a,**values,garmin_activity_id="123",ftp_at_activity=230)
        c=FakeGarmin([{"activityId":123}],raw)
        with patch("training.garmin_personal.timezone.localdate",side_effect=lambda value=None:a.date if value is None else value.date()):
            self.assertEqual(sync(c,self.a,14,backfill_hr=True)["hr_enriched"],1)
            self.assertEqual(sync(c,self.a,14,backfill_hr=True)["hr_enriched"],0)
        a.refresh_from_db()
        self.assertEqual(a.heart_rate_summary["samples"],5)
        self.assertEqual(a.ftp_at_activity,230)
        self.assertEqual(a.power_summary["samples"],5)
        self.assertEqual(Activity.objects.count(),1)
    def test_fit_roundtrip_identity_and_targets(self):
        w=Workout.objects.create(user=self.a,date=self.today,title="Sesión",minutes=6,steps=steps())
        path=f"/api/workouts/{w.pk}/fit/"
        r=self.client.get(path)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r["Content-Type"],"application/vnd.ant.fit")
        with fitdecode.FitReader(BytesIO(r.content),check_crc=fitdecode.CrcCheck.RAISE,error_handling=fitdecode.ErrorHandling.RAISE) as reader:
            messages=[m for m in reader if isinstance(m,fitdecode.FitDataMessage)]
        self.assertEqual(messages[0].get_value("type"),"workout")
        self.assertEqual(messages[1].get_value("num_valid_steps"),4)
        self.assertEqual(messages[1].get_value("sport"),"cycling")
        self.assertEqual([m.get_value("message_index") for m in messages[2:]],[0,1,2,3])
        self.assertEqual(messages[3].get_value("duration_time"),120)
        self.assertEqual(messages[3].get_value("custom_target_power_low"),1160)
        self.assertEqual(messages[4].get_value("custom_target_heart_rate_high"),255)
        self.assertEqual(self.client.get(path).content,r.content)
        second=Workout.objects.create(user=self.a,date=self.today,title=w.title,minutes=6,steps=steps())
        self.assertNotEqual(self.client.get(f"/api/workouts/{second.pk}/fit/")["Content-Disposition"],r["Content-Disposition"])
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(path).status_code,404)
    def test_workout_validation_and_plain_text_not_exported(self):
        w=Workout.objects.create(user=self.a,date=self.today,title="Text",minutes=6)
        self.assertEqual(self.client.get(f"/api/workouts/{w.pk}/fit/").status_code,400)
        self.assertEqual(self.client.patch(f"/api/workouts/{w.pk}/",{"steps":steps()},format="json").status_code,200)
        invalid=steps();invalid[1]["low"]=0
        self.assertEqual(self.client.patch(f"/api/workouts/{w.pk}/",{"steps":invalid},format="json").status_code,400)
        self.assertEqual(self.client.patch(f"/api/workouts/{w.pk}/",{"minutes":5},format="json").status_code,400)
    def test_import_plan_steps(self):
        plan={"sessions":[{"date":self.today.isoformat(),"title":"Example","minutes":6,"description":"Review","steps":steps()}]}
        path="/api/coach-plan/"
        self.assertEqual(self.client.post(path,{"plan":plan,"confirm":False},format="json").status_code,200)
        self.assertEqual(Workout.objects.count(),0)
        self.assertEqual(self.client.post(path,{"plan":plan,"confirm":True},format="json").json()["created"],1)
        self.assertEqual(Workout.objects.get(user=self.a).steps,steps())
        self.assertEqual(self.client.post(path,{"plan":plan,"confirm":True},format="json").json()["existing"],1)
