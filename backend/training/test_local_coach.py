from datetime import date,timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Activity,Profile,Workout,FTPRecord

class LocalCoachTests(TestCase):
    def setUp(self):
        self.today=date(2026,12,20)
        self.clock=patch("django.utils.timezone.localdate",return_value=self.today)
        self.clock.start();self.addCleanup(self.clock.stop)
        self.user=get_user_model().objects.create_user("cyclist")
        self.other=get_user_model().objects.create_user("other")
        self.client=APIClient();self.client.force_authenticate(self.user)
        self.profile=Profile.objects.create(user=self.user,weekly_hours=6,rest_days=[3],daily_limits={"0":75,"3":0})
        Activity.objects.create(user=self.user,date=self.today-timedelta(days=1),title="mine",minutes=75)
        Activity.objects.create(user=self.other,date=self.today-timedelta(days=1),title="private",minutes=500)
        Activity.objects.create(user=self.user,date=self.today,title="open",minutes=125)
    def post(self,body=None):
        return self.client.post("/api/local-coach/",{} if body is None else body,format="json")
    def test_analysis_owner_scope_and_open_day(self):
        r=self.post();self.assertEqual(r.status_code,200);p=r.json();self.assertEqual(p["status"],"analysis_only")
        w=p["summary"]["windows"]["last_7"];self.assertEqual(w["observed_sessions"],1);self.assertEqual(w["observed_minutes"],75)
        self.assertEqual(p["summary"]["excluded_open_day_sessions"],1)
        self.assertFalse(w["calendar_complete"]);self.assertFalse(p["prescription_enabled"])
        self.assertFalse(p["historical_calibration_verified"]);self.assertNotIn("tss",str(w))
        self.assertFalse(Workout.objects.exists())
    def test_legacy_client_read_only(self):
        r=self.post({"history_confirmed":True,"ready":True,"confirm":False})
        self.assertEqual(r.json()["status"],"analysis_only");self.assertEqual(r.json()["sessions"],[])
    def test_no_plan_save_or_fallback(self):
        r=self.post({"history_confirmed":True,"ready":True,"confirm":True,"plan":{"sessions":[]}})
        self.assertEqual(r.status_code,409);self.assertFalse(Workout.objects.exists())
    def test_no_client_identity_or_payload(self):
        for body in ({"user_id":self.other.pk},{"snapshot":{}},{"history_confirmed":True,"ready":"true","confirm":False}):
            self.assertEqual(self.post(body).status_code,400)
    def test_setup(self):
        r=self.client.get("/api/local-coach/").json()
        self.assertEqual(r["engine"],"0.28.0");self.assertFalse(r["plan_creation_enabled"])
    def test_unauthenticated(self):
        client=APIClient();self.assertIn(client.post("/api/local-coach/",{},format="json").status_code,(401,403))
    def test_conflicting_context_blocks(self):
        self.profile.daily_limits={"3":75};self.profile.save()
        p=self.post().json();self.assertEqual(p["status"],"blocked");self.assertIsNone(p["summary"])
    def test_historical_ftp_not_promoted(self):
        FTPRecord.objects.create(user=self.user,date=self.today,watts=230)
        r=self.post().json();self.assertFalse(r["historical_calibration_verified"])
        self.assertNotIn("ftp_historical_w",str(r));self.assertNotIn("tss",str(r))
    def test_planner_native_review(self):
        from .models import Competition,Wellbeing
        next_week=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        Competition.objects.create(user=self.user,title="Mine",date=next_week,discipline="mtb",priority="A")
        Competition.objects.create(user=self.other,title="Private",date=next_week+timedelta(days=7),discipline="road",priority="A")
        Wellbeing.objects.create(user=self.user,date=self.today,sleep=4,legs=4,stress=4,motivation=4)
        r=self.post({"action":"review_plan"});self.assertEqual(r.status_code,200)
        p=r.json();self.assertEqual(p["status"],"planning_review")
        self.assertEqual(p["season"][0]["focus"],"competition_review")
        self.assertEqual(p["season"][1]["focus"],"post_event_review")
        self.assertIn("race_duration_unknown",p["blockers"])
        self.assertIn("recent_days_not_verified",p["blockers"])
        self.assertNotIn("wellbeing_incomplete",p["blockers"])
        self.assertNotIn("Private",str(p));self.assertNotIn("Mine",str(p))
        self.assertEqual(p["sessions"],[]);self.assertFalse(p["prescription_enabled"])
        self.assertFalse(Workout.objects.exists())
    def test_planner_respects_existing_own_sessions_and_missing_wellbeing(self):
        start=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        Workout.objects.create(user=self.other,date=start,minutes=300,title="Other")
        p=self.post({"action":"review_plan"}).json()
        self.assertNotIn("existing_session_availability_conflict",p["blockers"])
        self.assertIn("wellbeing_incomplete",p["blockers"])
        Workout.objects.create(user=self.user,date=start,minutes=100,title="Own")
        p=self.post({"action":"review_plan"}).json()
        self.assertIn("existing_session_availability_conflict",p["blockers"])
        self.assertEqual(Workout.objects.count(),2)
    def test_planner_rejects_client_attestation(self):
        self.assertEqual(self.post({"action":"review_plan","verified_days":[]}).status_code,400)
        self.assertEqual(self.post({"action":"review_plan","confirm":True}).status_code,400)
    def test_planner_invalid_context_fails_closed(self):
        self.profile.daily_limits={"3":75};self.profile.save()
        p=self.post({"action":"review_plan"}).json()
        self.assertEqual(p["status"],"blocked");self.assertEqual(p["season"],[])
