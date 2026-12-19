from datetime import date, timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Activity, Competition, FTPRecord, HRThresholdRecord, Profile, SeasonBlock, Wellbeing, Workout


class LocalCoachTests(TestCase):
    def setUp(self):
        self.today = date(2026, 12, 19)
        self.clock = patch("django.utils.timezone.localdate", return_value=self.today)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.user = get_user_model().objects.create_user("cyclist")
        self.other = get_user_model().objects.create_user("other")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.profile = Profile.objects.create(user=self.user, weekly_hours=6, rest_days=[3],
            daily_limits={"0":75,"1":75,"2":75,"3":75,"4":75,"6":120}, experience="advanced",
            has_power=True,intensity_preference="power")
        for offset in (13,11,8,6,4,1):
            Activity.objects.create(user=self.user,date=self.today-timedelta(days=offset),title="cycling",minutes=75)
        FTPRecord.objects.create(user=self.user,date=self.today,watts=230)
        Wellbeing.objects.create(user=self.user,date=self.today,sleep=4,legs=4,stress=4,motivation=4)

    def post(self, **overrides):
        return self.client.post("/api/local-coach/",{"history_confirmed":True,"ready":True,"confirm":False,**overrides},format="json")

    def test_preview_bounds_and_confirmation(self):
        p=self.post().json()
        self.assertEqual(p["status"],"preview")
        self.assertEqual((p["start"],p["end"]),("2026-12-21","2026-12-27"))
        self.assertEqual(p["budget_minutes"],225)
        self.assertLessEqual(p["minutes"],225)
        self.assertLessEqual(len(p["sessions"]),3)
        self.assertFalse(Workout.objects.exists())
        for s in p["sessions"]:
            self.assertNotIn(date.fromisoformat(s["date"]).weekday(),[3,5])
            self.assertLessEqual(s["minutes"],75)
            self.assertEqual(sum(step["seconds"] for step in s["steps"]),s["minutes"]*60)
            self.assertTrue(all(step["target"]=="power" for step in s["steps"]))
        changed={"sessions":[{**s,"title":"changed"} for s in p["plan"]["sessions"]]}
        self.assertEqual(self.post(confirm=True,plan=changed).status_code,409)
        self.assertFalse(Workout.objects.exists())
        response=self.post(confirm=True,plan=p["plan"])
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()["created"],len(p["sessions"]))
        self.assertEqual(Workout.objects.filter(user=self.user).count(),len(p["sessions"]))
        self.assertEqual(self.post(confirm=True,plan=p["plan"]).status_code,409)

    def test_no_history_or_confirmations(self):
        self.assertEqual(self.post(ready=False).json()["status"],"blocked")
        self.assertEqual(self.post(history_confirmed=False).json()["status"],"blocked")
        self.assertEqual(self.post(ready="true").status_code,400)
        Activity.objects.filter(user=self.user).delete()
        Activity.objects.create(user=self.other,date=self.today-timedelta(days=1),title="private",minutes=300)
        self.assertEqual(self.post().json()["status"],"blocked")
        self.assertFalse(Workout.objects.exists())

    def test_competition_and_existing_sessions(self):
        existing=Workout.objects.create(user=self.user,date=date(2026,12,21),title="keep",minutes=30)
        Competition.objects.create(user=self.user,date=date(2026,12,25),title="race",discipline="mtb")
        SeasonBlock.objects.create(user=self.user,start=date(2026,12,21),end=date(2026,12,27),title="taper",focus="taper",weekly_minutes=150)
        p=self.post().json()
        self.assertEqual(p["status"],"preview")
        self.assertEqual(p["budget_minutes"],90)
        self.assertLessEqual(p["minutes"]+30,90)
        self.assertTrue(all(s["date"] not in ("2026-12-21","2026-12-24","2026-12-25","2026-12-26") for s in p["sessions"]))
        self.assertEqual(self.post(confirm=True,plan=p["plan"]).status_code,200)
        existing.refresh_from_db()
        self.assertEqual(existing.title,"keep")

    def test_reduced_volume_and_stale_preview(self):
        p=self.post().json()
        Wellbeing.objects.filter(user=self.user).update(sleep=2)
        self.assertEqual(self.post(confirm=True,plan=p["plan"]).status_code,409)
        low=self.post().json()
        self.assertEqual(low["budget_minutes"],135)
        self.assertTrue(all(s["minutes"]<=45 and s["title"]=="Rodaje de recuperación" for s in low["sessions"]))

    def test_sensor_fallback_and_pulse(self):
        FTPRecord.objects.filter(user=self.user).update(date=self.today-timedelta(days=181))
        p=self.post().json()
        self.assertTrue(all(step["target"]=="open" for s in p["sessions"] for step in s["steps"]))
        self.profile.has_power=False
        self.profile.has_hr=True
        self.profile.intensity_preference="heart_rate"
        self.profile.save()
        HRThresholdRecord.objects.create(user=self.user,date=self.today,vt1_bpm=135,vt2_bpm=170)
        p=self.post().json()
        self.assertTrue(all("135 ppm" in s["description"] for s in p["sessions"]))
        self.assertTrue(all(step["target"]=="open" for s in p["sessions"] for step in s["steps"]))

    def test_other_users_do_not_change_plan(self):
        p=self.post().json()
        Activity.objects.create(user=self.other,date=self.today-timedelta(days=1),title="private",minutes=600)
        Workout.objects.create(user=self.other,date=date(2026,12,21),title="private",minutes=200)
        self.assertEqual(self.post().json(),p)

    def test_setup_explains_free_text_and_does_not_require_optional_values(self):
        self.profile.daily_limits={}
        self.profile.availability="Lunes a viernes 75 minutos"
        self.profile.save()
        response=self.client.get("/api/local-coach/").json()
        self.assertFalse(response["ready"])
        self.assertIn("Disponibilidad diaria",response["missing"][0])
        self.assertEqual(response["days"][0]["minutes"],None)
        self.assertEqual(self.post().json()["status"],"blocked")
        self.profile.daily_limits={"0":75}
        self.profile.has_power=None
        self.profile.intensity_preference="unknown"
        self.profile.ftp=None
        self.profile.save()
        self.assertTrue(self.client.get("/api/local-coach/").json()["ready"])
        self.assertEqual(self.post().json()["status"],"preview")
