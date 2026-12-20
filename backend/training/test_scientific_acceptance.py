from datetime import date,timedelta
from io import BytesIO
from unittest.mock import patch
import fitdecode
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.db import IntegrityError
from rest_framework.test import APIClient
from .models import Activity,Profile,Workout,Wellbeing,ScientificPlanBaseline

class ScientificAcceptanceTests(TestCase):
    def setUp(self):
        self.today=date(2026,12,20)
        self.clock=patch("django.utils.timezone.localdate",return_value=self.today)
        self.mockclock=self.clock.start();self.addCleanup(self.clock.stop)
        self.user=get_user_model().objects.create_user("test_rider")
        self.other=get_user_model().objects.create_user("test_other")
        self.client=APIClient();self.client.force_authenticate(self.user)
        self.profile=Profile.objects.create(user=self.user,weekly_hours=4,rest_days=[3],daily_limits={str(i):0 if i==3 else 60 for i in range(7)})
        for offset in (1,3,5,8,10,12,15,17,19):
            Activity.objects.create(user=self.user,date=self.today-timedelta(days=offset),title="Example",minutes=45)
        Wellbeing.objects.create(user=self.user,date=self.today,sleep=4,legs=4,stress=4,motivation=4)
    def post(self,body):
        return self.client.post("/api/local-coach/",body,format="json")
    def offer(self):
        p=self.post({"action":"prepare_draft"}).json()
        review={"action":"preview_draft","ticket":p["ticket"],"confirmed_dates":[d["date"] for d in p["days"]],
                "calendar_reviewed":True,"efforts_reviewed":True,"load_reviewed":True,"symptoms_none":True}
        preview=self.post(review).json()
        self.assertEqual(preview["status"],"draft_for_human_review")
        self.assertTrue(preview["can_accept"])
        return preview,{"action":"accept_scientific_draft","offer":preview["acceptance_offer"],"review":review,"confirm":True}
    def test_explicit_acceptance_and_fit_roundtrip(self):
        existing=Workout.objects.create(user=self.user,date=date(2026,12,21),title="Existing",minutes=30)
        preview,body=self.offer()
        self.assertEqual(Workout.objects.count(),1);self.assertFalse(ScientificPlanBaseline.objects.exists())
        response=self.post(body);self.assertEqual(response.status_code,200)
        saved=response.json();self.assertEqual(saved["status"],"accepted")
        self.assertEqual(saved["created"],len(preview["sessions"]))
        baseline=ScientificPlanBaseline.objects.get(user=self.user)
        self.assertEqual(baseline.content["source"],"scientific_draft")
        self.assertIn(str(existing.pk),[r["id"] for r in baseline.content["sessions"]])
        workouts=list(Workout.objects.filter(user=self.user).exclude(pk=existing.pk))
        self.assertEqual(len(workouts),len(preview["sessions"]))
        for w in workouts:
            expected=next(r for r in preview["sessions"] if r["date"]==str(w.date))
            self.assertEqual(w.steps,expected["steps"])
            r=self.client.get(f"/api/workouts/{w.pk}/fit/");self.assertEqual(r.status_code,200)
            with fitdecode.FitReader(BytesIO(r.content),check_crc=fitdecode.CrcCheck.RAISE,error_handling=fitdecode.ErrorHandling.RAISE) as reader:
                messages=[m for m in reader if isinstance(m,fitdecode.FitDataMessage)]
            self.assertEqual(messages[0].get_value("type"),"workout")
            self.assertEqual(messages[1].get_value("num_valid_steps"),len(w.steps))
            self.assertEqual(sum(m.get_value("duration_time") for m in messages[2:]),w.minutes*60)
            self.assertTrue(all(m.get_value("target_type")=="open" for m in messages[2:]))
    def test_retry_does_not_duplicate_or_recreate(self):
        preview,body=self.offer();self.assertEqual(self.post(body).status_code,200)
        count=Workout.objects.count()
        self.assertEqual(self.post(body).json()["status"],"already_accepted")
        self.assertEqual(Workout.objects.count(),count)
        Workout.objects.filter(user=self.user).first().delete()
        self.assertEqual(self.post(body).json()["remaining_sessions"],count-1)
        self.assertEqual(Workout.objects.count(),count-1)
    def test_reject_modified_review_offer_and_foreign_account(self):
        _,body=self.offer()
        self.assertEqual(self.post({**body,"confirm":False}).status_code,400)
        self.assertEqual(self.post({**body,"sessions":[]}).status_code,400)
        review={**body["review"],"symptoms_none":False}
        self.assertEqual(self.post({**body,"review":review}).status_code,409)
        self.assertEqual(self.post({**body,"offer":body["offer"]+"x"}).status_code,409)
        self.client.force_authenticate(self.other);self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(Workout.objects.exists());self.assertFalse(ScientificPlanBaseline.objects.exists())
    def test_stale_data_and_existing_conflict(self):
        preview,body=self.offer()
        Workout.objects.create(user=self.user,date=date.fromisoformat(preview["sessions"][0]["date"]),minutes=10,title="New")
        self.assertEqual(self.post(body).status_code,409)
        self.assertEqual(Workout.objects.count(),1);self.assertFalse(ScientificPlanBaseline.objects.exists())
    def test_baseline_blocks_offer_and_accept(self):
        _,body=self.offer()
        Workout.objects.create(user=self.user,date=date(2026,12,21),minutes=20,title="New")
        p=self.post({"action":"prepare_baseline"}).json()
        self.assertEqual(self.post({"action":"confirm_baseline","ticket":p["ticket"],"confirm":True}).status_code,200)
        self.assertEqual(self.post(body).status_code,409)
        p=self.post({"action":"prepare_draft"}).json()
        review={**body["review"],"ticket":p["ticket"]}
        result=self.post(review).json()
        self.assertFalse(result.get("can_accept",False))
        self.assertNotIn("acceptance_offer",result)
    def test_atomic_rollback_on_archive_failure(self):
        _,body=self.offer()
        with patch("training.scientific_acceptance.ScientificPlanBaseline.objects.create",side_effect=IntegrityError("test")):
            self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(Workout.objects.exists());self.assertFalse(ScientificPlanBaseline.objects.exists())
    def test_accept_adaptive_preview(self):
        # Build a prospective reference and move the synthetic clock one week.
        w=Workout.objects.create(user=self.user,date=date(2026,12,21),minutes=60,title="Prior")
        p=self.post({"action":"prepare_baseline"}).json()
        self.assertEqual(self.post({"action":"confirm_baseline","ticket":p["ticket"],"confirm":True}).status_code,200)
        self.mockclock.return_value=date(2026,12,28)
        a=Activity.objects.create(user=self.user,date=w.date,minutes=45,title="Actual")
        Wellbeing.objects.create(user=self.user,date=date(2026,12,28),sleep=4,legs=4,stress=4,motivation=4)
        p=self.post({"action":"prepare_adaptation"}).json()
        review={"action":"preview_adaptation","ticket":p["ticket"],"confirmed_dates":[d["date"] for d in p["days"]],
                "session_outcomes":[{"session_id":str(w.pk),"status":"partial","activity_ids":[str(a.pk)]}],
                "decision":"maintain","reviewed_cap_minutes":None,"calendar_reviewed":True,"efforts_reviewed":True,
                "load_reviewed":True,"symptoms_none":True,"missed_reviewed":True,"unplanned_reviewed":True,
                "other_load_reviewed":True,"calendar_changes_reviewed":True}
        preview=self.post(review).json();self.assertTrue(preview["can_accept"])
        r=self.post({"action":"accept_scientific_draft","offer":preview["acceptance_offer"],"review":review,"confirm":True})
        self.assertEqual(r.status_code,200);self.assertEqual(ScientificPlanBaseline.objects.count(),2)
        self.assertLessEqual(sum(w.minutes for w in Workout.objects.filter(date__gte=date(2027,1,4))),45)
    def test_expired_acceptance_offer(self):
        with patch("django.core.signing.time.time",return_value=1000):
            _,body=self.offer()
        with patch("django.core.signing.time.time",return_value=1901):
            self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(Workout.objects.exists())

    def test_mid_transaction_input_change_rolls_back(self):
        _,body=self.offer()
        create=Workout.objects.create
        def changed(**kwargs):
            result=create(**kwargs)
            Profile.objects.filter(pk=self.profile.pk).update(weekly_hours=3)
            return result
        with patch("training.scientific_acceptance.Workout.objects.create",side_effect=changed):
            self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(Workout.objects.exists())
        self.assertFalse(ScientificPlanBaseline.objects.exists())
        self.profile.refresh_from_db();self.assertEqual(float(self.profile.weekly_hours),4)
