from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Activity,Workout,Event,Profile,Reference
from training.metrics import activity_metrics,summarize

class PlatformTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.a=U.objects.create_user(username="a",password="test-long-password-A!")
        self.b=U.objects.create_user(username="b",password="test-long-password-B!")
        self.client=APIClient()
        self.client.force_authenticate(self.a)
        self.today=timezone.localdate()
        self.activity=Activity.objects.create(user=self.b,title="private",date=self.today,minutes=60,normalized_power=230,ftp_at_activity=230)
    def test_metrics(self):
        self.assertEqual(activity_metrics(self.activity),{"if":1.0,"tss":100.0})
        self.assertEqual(summarize([self.activity],self.today)["tss_known"],100)
        self.activity.normalized_power=None
        self.assertIsNone(activity_metrics(self.activity)["tss"])
    def test_private_activity(self):
        self.assertEqual(self.client.get("/api/activities/").json(),[])
        self.assertEqual(self.client.get(f"/api/activities/{self.activity.pk}/").status_code,404)
        self.assertEqual(self.client.delete(f"/api/activities/{self.activity.pk}/").status_code,404)
    def test_private_workout(self):
        w=Workout.objects.create(user=self.b,title="private",date=self.today,minutes=60)
        self.assertEqual(self.client.get(f"/api/workouts/{w.pk}/").status_code,404)
    def test_activity_create(self):
        r=self.client.post("/api/activities/",{"title":"Test","date":str(self.today),"minutes":60,"normalized_power":200},format="json")
        self.assertEqual(r.status_code,201)
        self.assertIsNone(r.json()["metrics"]["tss"])
        self.assertEqual(Activity.objects.get(pk=r.json()["id"]).user,self.a)
    def test_profile_bounds(self):
        self.assertEqual(self.client.patch("/api/profile/",{"ftp":0},format="json").status_code,400)
        self.assertEqual(self.client.patch("/api/profile/",{"ftp":240},format="json").status_code,200)
    def test_dashboard_scope(self):
        self.assertEqual(self.client.get("/api/dashboard/").json()["week"]["activities"],0)
    def test_context_scope_and_review(self):
        Reference.objects.create(title="Not approved",url="https://example.com",summary="x")
        r=self.client.post("/api/coach-context/",{"question":"Carga semanal"},format="json")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["mode"],"context_only")
        self.assertEqual(r.json()["context"]["recent_activities"],[])
        self.assertEqual(r.json()["context"]["references"],[])
    def test_attendance(self):
        e=Event.objects.create(title="Salida",date=self.today)
        r=self.client.post(f"/api/events/{e.pk}/attendance/",{"joined":True},format="json")
        self.assertTrue(r.json()["joined"])
        self.assertEqual(r.json()["attendance"],1)
        self.assertEqual(self.client.post(f"/api/events/{e.pk}/attendance/",{"joined":"false"},format="json").status_code,400)
    def test_unauthenticated(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/dashboard/").status_code,401)
    def test_login_logout(self):
        self.client.force_authenticate(None)
        r=self.client.post("/api/login/",{"username":"a","password":"test-long-password-A!"},format="json")
        self.assertEqual(r.status_code,200)
        self.client.credentials(HTTP_AUTHORIZATION="Token "+r.json()["token"])
        self.assertEqual(self.client.get("/api/dashboard/").status_code,200)
        self.assertEqual(self.client.post("/api/logout/").status_code,204)
        self.assertEqual(self.client.get("/api/dashboard/").status_code,401)
    def test_mobile_web(self):
        r=self.client.get("/")
        self.assertEqual(r.status_code,200)
        self.assertContains(r,"Ciclismo IA")
