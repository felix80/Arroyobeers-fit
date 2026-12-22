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
    def test_pause_invalidates_outstanding_offer(self):
        _,body=self.offer()
        result=self.post({"action":"pause_training","revision":"none","confirm":True})
        self.assertEqual(result.status_code,200)
        self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(Workout.objects.exists())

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
    def test_empty_week_can_be_replanned_without_losing_history(self):
        _,first=self.offer()
        self.assertEqual(self.post(first).status_code,200)
        prior=ScientificPlanBaseline.objects.get()
        for w in Workout.objects.filter(user=self.user):
            self.assertEqual(self.client.delete(f"/api/workouts/{w.pk}/").status_code,204)
        self.assertEqual(self.post(first).json()["remaining_sessions"],0)
        self.assertFalse(Workout.objects.exists())
        preview,second=self.offer()
        self.assertTrue(preview["replanning"])
        self.assertEqual(preview["calendar_dates"],[])
        with patch("training.scientific_acceptance.ScientificPlanBaseline.objects.create",side_effect=IntegrityError()):
            self.assertEqual(self.post(second).status_code,409)
        self.assertFalse(Workout.objects.exists())
        self.assertTrue(ScientificPlanBaseline.objects.filter(pk=prior.pk,superseded_at=None).exists())
        self.assertEqual(self.post(second).json()["created"],len(preview["sessions"]))
        self.assertEqual(self.post(second).json()["status"],"already_accepted")
        self.assertEqual(self.post(first).status_code,409)
        self.assertEqual(ScientificPlanBaseline.objects.filter(superseded_at=None).count(),1)
        self.assertEqual(ScientificPlanBaseline.objects.get(pk=prior.pk).content,prior.content)
        self.assertEqual(ScientificPlanBaseline.objects.count(),2)

    def test_manual_reference_and_moved_session(self):
        w=Workout.objects.create(user=self.user,date=date(2026,12,22),title="Example",minutes=25)
        p=self.post({"action":"prepare_baseline"}).json()
        self.assertEqual(self.post({"action":"confirm_baseline","ticket":p["ticket"],"confirm":True}).status_code,200)
        w.date+=timedelta(days=7)
        w.save()
        self.assertIn("trasladaron",self.post({"action":"prepare_baseline"}).json()["notice"])
        w.delete()
        preview,body=self.offer()
        self.assertTrue(preview["replanning"])
        self.assertEqual(self.post(body).status_code,200)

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

    def daily_setup(self,mode=None,kind="easy"):
        if mode:
            from .models import FTPRecord,HRThresholdRecord
            self.profile.has_hr=self.profile.has_power=True
            self.profile.save()
            FTPRecord.objects.create(user=self.user,watts=238,date=self.today)
            HRThresholdRecord.objects.create(user=self.user,date=self.today,vt1_bpm=139,vt2_bpm=165)
        _,body=self.offer()
        if mode:
            body["review"]["structure"]=dict(mode=mode,kind=kind,confirmed=True)
            body["offer"]=self.post(body["review"]).json()["acceptance_offer"]
        self.assertEqual(self.post(body).status_code,200)
        baseline=ScientificPlanBaseline.objects.get(user=self.user)
        self.assertIn("daily_plan",baseline.content)
        first=Workout.objects.filter(user=self.user).order_by("date").first()
        self.mockclock.return_value=first.date
        Wellbeing.objects.create(user=self.user,date=first.date,sleep=4,legs=4,stress=4,motivation=4)
        p=self.post({"action":"prepare_daily"}).json()
        self.assertEqual(p["status"],"review_required",p)
        review={"action":"preview_daily","ticket":p["ticket"],"confirmed_dates":[d["date"] for d in p["days"]],
                "session_outcomes":[],"today_state":"not_started_confirmed","load_status":"stable_for_draft",
                "recovery_mode":"manual","reduction_cap_minutes":None}
        from .daily_adaptation import FLAGS
        review.update({k:True for k in FLAGS})
        return first,review

    def test_daily_preview_preserves_or_shortens_only(self):
        first,review=self.daily_setup()
        n=Workout.objects.count()
        r=self.post(review)
        self.assertEqual(r.status_code,200,r.json())
        self.assertEqual(r.json()["action"],"maintain_existing_for_review",r.json())
        self.assertEqual(r.json()["proposal"]["minutes_cap"],first.minutes)
        if first.minutes>=25:
            r=self.post({**review,"reduction_cap_minutes":first.minutes-5}).json()
            self.assertEqual(r["action"],"shorten_easy_for_review",r)
            self.assertEqual(r["proposal"]["minutes_cap"],first.minutes-5)
        r=self.post({**review,"reduction_cap_minutes":0}).json()
        self.assertEqual(r["action"],"review_cancel_session",r)
        self.assertEqual(Workout.objects.count(),n)
        first.refresh_from_db();self.assertEqual(first.minutes,self.post(review).json()["proposal"]["minutes_cap"])

    def test_daily_garmin_not_validated_and_symptoms_block(self):
        _,review=self.daily_setup()
        r=self.post({**review,"recovery_mode":"garmin"}).json()
        self.assertIsNone(r["proposal"]);self.assertIn("current_wearable_review_missing",r["blockers"])
        r=self.post({**review,"symptoms_none":False}).json()
        self.assertEqual(r["action"],"hold_for_safety_review");self.assertIsNone(r["proposal"])
        r=self.post({**review,"confirmed_dates":[]}).json()
        self.assertIn("recent_calendar_incomplete",r["blockers"]);self.assertIsNone(r["proposal"])
        r=self.post({**review,"load_status":"fatigue_review"}).json()
        self.assertEqual(r["action"],"review_recovery_or_rest");self.assertIsNone(r["proposal"])

    def test_daily_activity_and_calendar_changes_invalidate_ticket(self):
        first,review=self.daily_setup()
        Activity.objects.create(user=self.user,date=first.date,title="Today",minutes=10)
        self.assertEqual(self.post(review).status_code,409)
        p=self.post({"action":"prepare_daily"}).json()
        self.assertTrue(p["started"])
        r=self.post({**review,"ticket":p["ticket"]}).json()
        self.assertEqual(r["action"],"already_trained_no_extra");self.assertIsNone(r["proposal"])
        first.minutes+=1;first.save()
        self.assertEqual(self.post({"action":"prepare_daily"}).json()["status"],"blocked")

    def test_daily_foreign_ticket_and_no_retroactive_reference(self):
        _,review=self.daily_setup()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.post({"action":"prepare_daily"}).json()["status"],"blocked")
        self.assertEqual(self.post(review).status_code,409)

    def daily_offer(self,cancel=False):
        first,review=self.daily_setup()
        original=first.minutes
        self.assertGreaterEqual(original,25)
        review={**review,"reduction_cap_minutes":0 if cancel else original-5}
        preview=self.post(review).json()
        self.assertTrue(preview["can_accept"],preview)
        return first,review,preview,{"action":"accept_daily","offer":preview["daily_offer"],"review":review,"confirm":True}

    def test_daily_accept_rebuild_fit_and_keep_reference(self):
        from .models import ScientificDailyAmendment
        first,review,preview,body=self.daily_offer()
        original=first.minutes
        baseline=ScientificPlanBaseline.objects.get(user=self.user)
        old_content=baseline.content
        old_fit=self.client.get(f"/api/workouts/{first.pk}/fit/").content
        result=self.post(body)
        self.assertEqual(result.status_code,200,result.json())
        self.assertEqual(result.json()["after_minutes"],original-5)
        first.refresh_from_db();self.assertEqual(first.minutes,original-5)
        baseline.refresh_from_db();self.assertEqual(baseline.content,old_content)
        amendment=ScientificDailyAmendment.objects.get(baseline=baseline)
        self.assertEqual(amendment.content["before"]["minutes"],original)
        self.assertIn("explicit_daily_cap",amendment.content["reason_codes"])
        from .daily_acceptance import effective_plan
        effective,chain=effective_plan(baseline,first.date)
        self.assertEqual(effective["weekly_cap_minutes"],old_content["daily_plan"]["weekly_cap_minutes"]-5)
        self.assertEqual(effective["revision"],2)
        self.assertEqual(len(chain),1)
        response=self.client.get(f"/api/workouts/{first.pk}/fit/");self.assertNotEqual(response.content,old_fit)
        with fitdecode.FitReader(BytesIO(response.content),check_crc=fitdecode.CrcCheck.RAISE,error_handling=fitdecode.ErrorHandling.RAISE) as reader:
            steps=[m for m in reader if isinstance(m,fitdecode.FitDataMessage) and m.name=="workout_step"]
        self.assertEqual(sum(m.get_value("duration_time") for m in steps),first.minutes*60)
        self.assertTrue(all(m.get_value("target_type")=="open" for m in steps))
        self.assertEqual(self.post(body).json()["status"],"already_accepted")
        self.assertEqual(ScientificDailyAmendment.objects.count(),1)
        p=self.post({"action":"prepare_daily"}).json();self.assertEqual(p["status"],"review_required")
        self.assertFalse(self.post({**review,"ticket":p["ticket"],"reduction_cap_minutes":0}).json()["can_accept"])

    def test_daily_accept_cancel_only_explicit_zero(self):
        from .models import ScientificDailyAmendment
        first,review,preview,body=self.daily_offer(cancel=True)
        n=Workout.objects.count()
        self.assertEqual(self.post(body).status_code,200)
        self.assertFalse(Workout.objects.filter(pk=first.pk).exists())
        self.assertEqual(Workout.objects.count(),n-1)
        self.assertIsNone(ScientificDailyAmendment.objects.get().content["after"])
        self.assertEqual(ScientificDailyAmendment.objects.get().content["reason_codes"],["explicit_zero_daily_cap"])
        self.assertEqual(self.post(body).json()["status"],"already_accepted")
        self.assertEqual(self.post({"action":"prepare_daily"}).json()["status"],"review_required")

    def test_daily_accept_reject_stale_tampered_foreign_and_unconfirmed(self):
        from .models import ScientificDailyAmendment
        first,review,preview,body=self.daily_offer()
        self.assertEqual(self.post({**body,"confirm":False}).status_code,400)
        self.assertEqual(self.post({**body,"review":{**review,"reduction_cap_minutes":0}}).status_code,409)
        self.client.force_authenticate(self.other);self.assertEqual(self.post(body).status_code,409)
        self.client.force_authenticate(self.user)
        Activity.objects.create(user=self.user,date=first.date,title="Training today",minutes=5)
        self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(ScientificDailyAmendment.objects.exists())
        original=first.minutes;first.refresh_from_db();self.assertEqual(first.minutes,original)

    def test_daily_accept_atomic_rollback_and_chain_corruption(self):
        from .models import ScientificDailyAmendment
        first,review,preview,body=self.daily_offer()
        original=first.minutes
        with patch("training.daily_acceptance.ScientificDailyAmendment.objects.create",side_effect=IntegrityError("test")):
            self.assertEqual(self.post(body).status_code,409)
        first.refresh_from_db();self.assertEqual(first.minutes,original)
        self.assertFalse(ScientificDailyAmendment.objects.exists())
        self.assertEqual(self.post(body).status_code,200)
        ScientificDailyAmendment.objects.update(content_digest="0"*64)
        self.assertEqual(self.post({"action":"prepare_daily"}).status_code,400)

    def targeted_daily(self,mode):
        w,review=self.daily_setup(mode)
        original=w.steps
        review["reduction_cap_minutes"]=w.minutes-5
        preview=self.post(review).json()
        self.assertTrue(preview["can_accept"],preview)
        self.assertEqual(self.post(dict(action="accept_daily",review=review,offer=preview["daily_offer"],confirm=True)).status_code,200)
        w.refresh_from_db()
        self.assertEqual(w.minutes,review["reduction_cap_minutes"])
        self.assertEqual(len(original),len(w.steps))
        for before,after in zip(original,w.steps):
            self.assertEqual(dict(before,seconds=after["seconds"]),after)
        self.assertEqual(self.client.get(f"/api/workouts/{w.pk}/fit/").status_code,200)

    def test_power_daily(self):
        self.targeted_daily("power")

    def test_hr_daily(self):
        self.targeted_daily("hr")

    def test_explicit_interval_replacement(self):
        Activity.objects.filter(user=self.user).update(minutes=60)
        w,review=self.daily_setup("power","tempo")
        self.assertEqual(w.title,"Tempo")
        self.assertFalse(self.post(review).json()["can_accept"])
        review["reduction_cap_minutes"]=30
        result=self.post(review).json()
        self.assertTrue(result["can_accept"],result)
        self.assertEqual(result["change"]["action"],"replace")
        w.refresh_from_db()
        self.assertEqual(w.title,"Tempo")
        body=dict(action="accept_daily",review=review,offer=result["daily_offer"],confirm=True)
        response=self.post(body)
        self.assertEqual(response.status_code,200,response.json())
        w.refresh_from_db()
        self.assertEqual(w.title,"Recuperación suave")
        self.assertEqual(w.minutes,30)
        self.assertTrue(all(s["target"]=="open" for s in w.steps))
