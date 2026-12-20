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

    def draft_fixture(self):
        from .models import Wellbeing
        # Synthetic duration only; no real user data or device calibration.
        for offset in (3,5,8,10,12,15,17,19):
            Activity.objects.create(user=self.user,date=self.today-timedelta(days=offset),title="Example",minutes=45)
        self.profile.daily_limits={"0":60,"1":60,"2":60,"3":0,"4":60,"5":90,"6":90}
        self.profile.save()
        Wellbeing.objects.create(user=self.user,date=self.today,sleep=4,legs=4,stress=4,motivation=4)
        check=self.post({"action":"prepare_draft"}).json()
        return check,{"action":"preview_draft","ticket":check["ticket"],
                      "confirmed_dates":[d["date"] for d in check["days"]],
                      "calendar_reviewed":True,"efforts_reviewed":True,"load_reviewed":True,"symptoms_none":True}

    def test_self_review_draft_preview_only(self):
        check,body=self.draft_fixture()
        self.assertEqual(len(check["days"]),20)
        self.assertNotIn(str(self.today),body["confirmed_dates"])
        self.assertLess(max(d["minutes"] for d in check["days"]),500)
        response=self.post(body);self.assertEqual(response.status_code,200)
        result=response.json();self.assertEqual(result["status"],"draft_for_human_review")
        self.assertTrue(result["sessions"]);self.assertEqual(result["calendar_source"],"athlete_self_attestation")
        self.assertFalse(result["prescription_enabled"]);self.assertFalse(result["historical_calibration_verified"])
        self.assertFalse(result["automatic_save"]);self.assertEqual(result["plan"]["sessions"],[])
        self.assertFalse(Workout.objects.exists())
        self.assertTrue(all(st["target"]=="open" and st["low"] is None and st["high"] is None for r in result["sessions"] for st in r["steps"]))
        self.assertNotIn("power",str(result["sessions"]))
        self.assertTrue(all(date.fromisoformat(r["date"]).weekday()!=3 for r in result["sessions"]))

    def test_incomplete_review_no_draft(self):
        _,body=self.draft_fixture()
        body["confirmed_dates"].pop();body["symptoms_none"]=False
        p=self.post(body).json();self.assertEqual(p["status"],"blocked")
        self.assertIn("history_not_confirmed",p["blockers"]);self.assertIn("current_symptoms_not_cleared",p["blockers"])
        self.assertEqual(p["sessions"],[])

    def test_draft_ticket_owner_tamper_and_expiry(self):
        _,body=self.draft_fixture()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.post(body).status_code,409)
        self.client.force_authenticate(self.user)
        with patch("django.core.signing.time.time",return_value=0):
            old=self.post({"action":"prepare_draft"}).json()["ticket"]
        with patch("django.core.signing.time.time",return_value=901):
            self.assertEqual(self.post({**body,"ticket":old}).status_code,409)
        self.assertEqual(self.post({**body,"ticket":body["ticket"]+"x"}).status_code,409)

    def test_draft_ticket_invalidated_by_new_data(self):
        _,body=self.draft_fixture()
        Activity.objects.create(user=self.user,date=self.today-timedelta(days=2),title="New",minutes=10)
        self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(Workout.objects.exists())

    def test_draft_ticket_invalidated_by_calendar_edit(self):
        start=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        w=Workout.objects.create(user=self.user,date=start,minutes=30,title="Planned")
        _,body=self.draft_fixture()
        w.title="Changed";w.save()
        self.assertEqual(self.post(body).status_code,409)

    def test_invalid_day_and_payload_rejected(self):
        _,body=self.draft_fixture()
        for change in ({"confirmed_dates":[str(self.today)]},{"confirmed_dates":[body["confirmed_dates"][0]]*2},
                       {"symptoms_none":"true"},{"calibration":{"ftp":300}},{"confirm":True}):
            self.assertEqual(self.post({**body,**change}).status_code,400)
        self.assertEqual(self.post({"action":"prepare_draft","user_id":self.other.pk}).status_code,400)

    def test_competition_and_poor_wellbeing_block_draft(self):
        from .models import Competition,Wellbeing
        _,body=self.draft_fixture()
        next_week=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        Competition.objects.create(user=self.user,title="Example race",date=next_week,discipline="road")
        Wellbeing.objects.filter(user=self.user,date=self.today).update(sleep=1)
        check=self.post({"action":"prepare_draft"}).json()
        p=self.post({**body,"ticket":check["ticket"]}).json()
        self.assertEqual(p["status"],"blocked");self.assertIn("race_duration_unknown",p["blockers"])
        self.assertIn("wellbeing_review_required",p["blockers"])
