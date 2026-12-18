from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Activity,Workout,Competition,SeasonBlock,Profile

class CalendarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a=get_user_model().objects.create_user("calendar_a")
        cls.b=get_user_model().objects.create_user("calendar_b")
        cls.today=timezone.localdate()
        cls.w=Workout.objects.create(user=cls.a,date=cls.today,title="Plan",minutes=60,actual_minutes=55,completed=True)
        cls.activity=Activity.objects.create(user=cls.a,date=cls.today,title="Recorded",minutes=50)
        cls.other=Activity.objects.create(user=cls.b,date=cls.today,title="Private",minutes=999)
    def setUp(self):
        self.client=APIClient()
        self.client.force_authenticate(self.a)
    def link(self,w,activity):
        return self.client.post(f"/api/workouts/{w.pk}/link-activity/",{"activity_id":activity},format="json")
    def calendar(self):
        return self.client.get("/api/calendar/",{"start":str(self.today),"end":str(self.today+timedelta(days=6))})
    def test_calendar_private_and_bounded(self):
        Workout.objects.create(user=self.b,date=self.today,title="Private",minutes=999)
        Competition.objects.create(user=self.b,title="Private",date=self.today,discipline="road")
        r=self.calendar()
        self.assertEqual(r.status_code,200)
        d=r.json()
        self.assertEqual(len(d["workouts"]),1)
        self.assertEqual(len(d["activities"]),1)
        self.assertEqual(d["competitions"],[])
        self.assertEqual(d["summary"]["matched_minutes"],55)
        self.assertEqual(d["summary"]["completion_pct"],100)
        self.assertEqual(self.client.get("/api/calendar/",{"start":str(self.today),"end":str(self.today+timedelta(days=42))}).status_code,400)
    def test_link_dedup_and_unlink(self):
        self.assertEqual(self.link(self.w,self.other.pk).status_code,400)
        self.assertEqual(self.link(self.w,self.activity.pk).status_code,200)
        self.assertEqual(self.link(self.w,self.activity.pk).status_code,200)
        w2=Workout.objects.create(user=self.a,date=self.today,title="Other",minutes=30)
        self.assertEqual(self.link(w2,self.activity.pk).status_code,409)
        d=self.calendar().json()["summary"]
        self.assertEqual(d["matched_minutes"],50)
        self.assertEqual(d["unlinked_recorded_minutes"],0)
        self.assertEqual(d["completion_pct"],50)
        self.assertEqual(self.link(self.w,None).status_code,200)
        self.assertEqual(self.calendar().json()["summary"]["matched_minutes"],55)
    def test_link_wrong_day_and_readonly_patch(self):
        different=Activity.objects.create(user=self.a,date=self.today-timedelta(days=1),title="Older",minutes=40)
        self.assertEqual(self.link(self.w,different.pk).status_code,400)
        self.client.patch(f"/api/workouts/{self.w.pk}/",{"linked_activity":self.other.pk},format="json")
        self.w.refresh_from_db()
        self.assertIsNone(self.w.linked_activity_id)
        self.link(self.w,self.activity.pk)
        self.assertEqual(self.client.patch(f"/api/workouts/{self.w.pk}/",{"date":str(self.today+timedelta(days=1))},format="json").status_code,400)
        self.activity.delete()
        self.w.refresh_from_db()
        self.assertIsNone(self.w.linked_activity_id)
    def test_season_private_and_dates(self):
        b=SeasonBlock.objects.create(user=self.b,title="Private",start=self.today,end=self.today+timedelta(days=9),focus="base")
        body={"title":"Base","start":str(self.today),"end":str(self.today+timedelta(days=10)),"focus":"base","weekly_minutes":300}
        r=self.client.post("/api/season-blocks/",body,format="json")
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(self.client.post("/api/season-blocks/",body,format="json").status_code,400)
        self.assertEqual(self.client.get(f"/api/season-blocks/{b.pk}/").status_code,404)
        self.assertEqual(self.client.post("/api/season-blocks/",{**body,"end":str(self.today-timedelta(days=1))},format="json").status_code,400)
        r=self.client.post("/api/coach-context/",{"task":"season","question":"Temporada"},format="json")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["context"]["season_blocks"][0]["weekly_minutes"],300)
    def test_plan_availability(self):
        day=self.today+timedelta(days=1)
        p=Profile.objects.create(user=self.a,rest_days=[day.weekday()])
        body={"plan":{"sessions":[{"date":str(day),"title":"Test","minutes":60,"description":"Test"}]},"confirm":False}
        r=self.client.post("/api/coach-plan/",body,format="json")
        self.assertTrue(r.json()["has_conflicts"])
        self.assertIn("descanso",r.json()["sessions"][0]["issue"])
        body["confirm"]=True
        self.assertEqual(self.client.post("/api/coach-plan/",body,format="json").status_code,400)
        p.rest_days=[]
        p.daily_limits={str(day.weekday()):30}
        p.save()
        self.assertEqual(self.client.post("/api/coach-plan/",body,format="json").status_code,400)
        self.assertEqual(Workout.objects.filter(user=self.a).count(),1)
