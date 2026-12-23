from datetime import date,timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Activity,Profile,Workout,Wellbeing,ScientificPlanBaseline

class AdaptiveCoachTests(TestCase):
    def setUp(self):
        self.today=date(2026,12,20)
        self.clock=patch("django.utils.timezone.localdate",return_value=self.today)
        self.mockclock=self.clock.start();self.addCleanup(self.clock.stop)
        self.user=get_user_model().objects.create_user("test_rider")
        self.other=get_user_model().objects.create_user("test_other")
        self.client=APIClient();self.client.force_authenticate(self.user)
        self.profile=Profile.objects.create(user=self.user,weekly_hours=4,rest_days=[3],daily_limits={str(i):0 if i==3 else 60 for i in range(7)})
        self.week=date(2026,12,21)
        self.workout=Workout.objects.create(user=self.user,date=self.week,minutes=60,title="Sample planned session")
        self.other_workout=Workout.objects.create(user=self.other,date=self.week,minutes=180,title="Other private")
    def post(self,body):
        return self.client.post("/api/local-coach/",body,format="json")
    def capture(self):
        p=self.post({"action":"prepare_baseline"}).json()
        self.assertEqual(p["status"],"review_required")
        self.assertEqual(len(p["sessions"]),1)
        self.assertNotIn("Other private",str(p))
        body={"action":"confirm_baseline","ticket":p["ticket"],"confirm":True}
        self.assertEqual(self.post(body).json()["status"],"archived")
        return body
    def advance(self):
        self.mockclock.return_value=date(2026,12,28)
        a=Activity.objects.create(user=self.user,date=self.week,minutes=45,title="Example actual")
        Activity.objects.create(user=self.user,date=self.week-timedelta(days=5),minutes=50,title="Example before")
        other=Activity.objects.create(user=self.other,date=self.week,minutes=500,title="Other private actual")
        Wellbeing.objects.create(user=self.user,date=date(2026,12,28),sleep=4,legs=4,stress=4,motivation=4)
        return a,other
    def confirmed_review(self):
        self.capture()
        a,other=self.advance()
        p=self.post({"action":"prepare_adaptation"}).json()
        self.assertEqual(p["status"],"review_required")
        self.assertEqual(len(p["observed_activities"]),1)
        self.assertNotIn("Other private",str(p))
        return {"action":"preview_adaptation","ticket":p["ticket"],
                "confirmed_dates":[d["date"] for d in p["days"]],
                "session_outcomes":[{"session_id":str(self.workout.pk),"status":"partial","activity_ids":[str(a.pk)]}],
                "decision":"maintain","reviewed_cap_minutes":None,"calendar_reviewed":True,
                "efforts_reviewed":True,"load_reviewed":True,"symptoms_none":True,
                "missed_reviewed":True,"unplanned_reviewed":True,"other_load_reviewed":True,"calendar_changes_reviewed":True},other
    def test_baseline_is_one_per_week_and_preserved_after_edit(self):
        body=self.capture()
        self.assertEqual(self.post(body).status_code,409)
        self.assertEqual(self.post({"action":"prepare_baseline"}).json()["status"],"already_archived")
        saved=ScientificPlanBaseline.objects.get(user=self.user)
        self.assertEqual(saved.content["sessions"][0]["minutes"],60)
        self.workout.minutes=20;self.workout.save();self.workout.delete()
        saved.refresh_from_db();self.assertEqual(saved.content["sessions"][0]["minutes"],60)
        with self.assertRaises(ValueError):saved.save()
        self.assertEqual(Workout.objects.count(),1)
    def test_archive_ticket_bound_to_owner_and_future(self):
        p=self.post({"action":"prepare_baseline"}).json()
        body={"action":"confirm_baseline","ticket":p["ticket"],"confirm":True}
        self.client.force_authenticate(self.other);self.assertEqual(self.post(body).status_code,409)
        self.client.force_authenticate(self.user)
        self.mockclock.return_value=self.week
        self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(ScientificPlanBaseline.objects.exists())
    def test_archive_stale_on_calendar_edit_and_explicit_confirmation(self):
        p=self.post({"action":"prepare_baseline"}).json()
        body={"action":"confirm_baseline","ticket":p["ticket"],"confirm":False}
        self.assertEqual(self.post(body).status_code,400)
        self.workout.minutes=50;self.workout.save()
        self.assertEqual(self.post({**body,"confirm":True}).status_code,409)
    def test_no_retroactive_reference(self):
        self.advance()
        p=self.post({"action":"prepare_adaptation"}).json()
        self.assertEqual(p["status"],"blocked");self.assertFalse(ScientificPlanBaseline.objects.exists())
    def test_native_adaptation_does_not_make_up_load(self):
        body,_=self.confirmed_review()
        self.assertEqual(self.post(body).status_code,200)
        p=self.post(body).json()
        self.assertEqual(p["status"],"draft_for_human_review")
        self.assertEqual(p["adherence"]["planned_minutes"],60)
        self.assertEqual(p["adherence"]["observed_minutes"],45)
        self.assertEqual(p["nonprogression_ceiling_minutes"],45)
        self.assertLessEqual(p["draft_minutes"],45)
        self.assertFalse(p["automatic_progression"]);self.assertFalse(p["automatic_save"])
        self.assertNotIn("stored_np_tss",str(p));self.assertTrue(all(st["target"]=="open" and st["low"] is None and st["high"] is None for r in p["sessions"] for st in r["steps"]))
        self.assertEqual(Workout.objects.count(),2)
    def test_unknown_progression_and_foreign_links_block(self):
        body,other=self.confirmed_review()
        p=self.post({**body,"session_outcomes":[],"decision":"consider_progression"}).json()
        self.assertIn("unresolved_session_outcomes",p["blockers"])
        self.assertIn("automatic_progression_disabled",p["blockers"])
        self.assertEqual(p["sessions"],[])
        bad={**body,"session_outcomes":[{"session_id":str(self.workout.pk),"status":"completed","activity_ids":[str(other.pk)]}]}
        self.assertEqual(self.post(bad).status_code,400)
    def test_reduced_cap_and_stale_review(self):
        body,_=self.confirmed_review()
        p=self.post({**body,"decision":"reduce","reviewed_cap_minutes":30}).json()
        self.assertEqual(p["status"],"draft_for_human_review");self.assertLessEqual(p["draft_minutes"],30)
        p=self.post({**body,"decision":"reduce","reviewed_cap_minutes":45}).json()
        self.assertIn("explicit_lower_reviewed_cap_required",p["blockers"])
        self.profile.weekly_hours=3;self.profile.save()
        self.assertEqual(self.post(body).status_code,409)
    def test_cascade_user_and_tampered_archive(self):
        self.capture();self.advance()
        baseline=ScientificPlanBaseline.objects.get(user=self.user)
        ScientificPlanBaseline.objects.filter(pk=baseline.pk).update(content_digest="0"*64)
        self.assertEqual(self.post({"action":"prepare_adaptation"}).status_code,400)
        self.user.delete();self.assertFalse(ScientificPlanBaseline.objects.exists())

    def test_taper_does_not_override_partial_session_ceiling(self):
        from .models import Competition
        Competition.objects.create(user=self.user,date=date(2027,1,24),priority="A",discipline="mtb",title="A")
        body,_=self.confirmed_review()
        body["event_review"]={"confirmed":True,"race_minutes":{},"cap_minutes":90}
        result=self.post(body).json()
        self.assertEqual(result["basis"]["budget"]["cap_minutes"],45)
        self.assertEqual(result["draft_minutes"],45)
        body.update(decision="reduce",reviewed_cap_minutes=30)
        self.assertEqual(self.post(body).json()["draft_minutes"],30)

    def test_explicit_progression_within_observed_ceiling(self):
        self.profile.daily_limits={str(i):0 if i==3 else 75 for i in range(7)};self.profile.save()
        self.capture()
        a,_=self.advance()
        a.minutes=70;a.save()
        Activity.objects.filter(user=self.user,date__lt=self.week).update(minutes=70)
        p=self.post({"action":"prepare_adaptation"}).json()
        body={"action":"preview_adaptation","ticket":p["ticket"],
              "confirmed_dates":[d["date"] for d in p["days"]],
              "session_outcomes":[{"session_id":str(self.workout.pk),"status":"completed","activity_ids":[str(a.pk)]}],
              "decision":"consider_progression","reviewed_cap_minutes":66,"calendar_reviewed":True,
              "efforts_reviewed":True,"load_reviewed":True,"symptoms_none":True,"missed_reviewed":True,
              "unplanned_reviewed":True,"other_load_reviewed":True,"calendar_changes_reviewed":True}
        result=self.post(body).json()
        self.assertEqual(result["status"],"draft_for_human_review",result)
        self.assertEqual(result["reviewed_progression_ceiling_minutes"],66)
        self.assertEqual(result["basis"]["budget"]["cap_minutes"],66)
        self.assertLessEqual(result["draft_minutes"],66)
        self.assertFalse(result["automatic_progression"])
        self.assertTrue(all(s["intensity"]!="interval" for w in result["sessions"] for s in w["steps"]))
        blocked=self.post({**body,"reviewed_cap_minutes":67}).json()
        self.assertIn("reviewed_progression_not_supported",blocked["blockers"])
        self.assertFalse(blocked["sessions"])
        blocked=self.post({**body,"reviewed_cap_minutes":None}).json()
        self.assertIn("reviewed_progression_not_supported",blocked["blockers"])
        self.assertEqual(Workout.objects.count(),2)
