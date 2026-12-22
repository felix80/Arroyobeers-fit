from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from cycling_engine import InputError
from .models import Activity,Workout,ScientificPlanBaseline
from .adaptive_coach import _archive_digest
from .daily_adaptation import WORKOUT_FIELDS,workout_hash
from .followup import report,compare_steps
from .learning_review import change


class FollowupTests(TestCase):
    def setUp(self):
        self.today=timezone.localdate()
        self.week=self.today-timedelta(days=self.today.weekday()+7)
        self.u=get_user_model().objects.create_user("test_followup")
        self.v=get_user_model().objects.create_user("test_followup_foreign")
        self.client=APIClient();self.client.force_authenticate(self.u)
        self.a=Activity.objects.create(user=self.u,title="Ride",date=self.week,minutes=30,duration_seconds=1700,source="garmin")
        self.w=Workout.objects.create(user=self.u,title="Ride",date=self.week,minutes=30,completed=True,
                   linked_activity=self.a,actual_minutes=29,rpe=0)
        row={"id":str(self.w.pk),"date":str(self.week),"minutes":30,"title":"Ride"}
        plan={"sessions":[{**row,"kind":"endurance","workout_fingerprint":workout_hash({k:getattr(self.w,k) for k in WORKOUT_FIELDS})}],
              "weekly_cap_minutes":30,"revision":1}
        content={"sessions":[row],"daily_plan":plan}
        d=self.week-timedelta(days=1)
        self.b=ScientificPlanBaseline.objects.create(user=self.u,week_start=self.week,captured_on=d,
                      content=content,content_digest=_archive_digest(self.u.pk,self.week,d,content))

    def test_followup_separates_duration_rpe_and_plan(self):
        r=report(self.u,self.today)
        self.assertEqual(r["counts"]["marked_completed_linked"],1)
        row=r["rows"][0]
        self.assertEqual(row["rpe"],0)
        self.assertEqual(row["srpe_reported"],0)
        self.assertEqual(row["linked_timer_minutes"],28.33)
        self.assertEqual(row["duration_difference_minutes"],-1.67)
        self.assertFalse(row["step_review_available"])
        self.assertFalse(r["automatic_training_decision"])
        self.assertEqual(Workout.objects.count(),1)
        self.assertEqual(report(self.v,self.today)["reference_sessions"],0)

    def test_edit_no_longer_comparable_and_delete_unknown(self):
        Workout.objects.filter(pk=self.w.pk).update(title="Changed")
        r=report(self.u,self.today)
        self.assertEqual(r["rows"][0]["status"],"calendar_changed")
        self.assertIsNone(r["rows"][0]["srpe_reported"])
        self.w.delete()
        self.assertEqual(report(self.u,self.today)["rows"][0]["status"],"missing_calendar_row")

    def test_bad_reference_and_supersession(self):
        ScientificPlanBaseline.objects.filter(pk=self.b.pk).update(content_digest="0"*64)
        self.assertEqual(report(self.u,self.today)["invalid_references"],1)
        self.assertEqual(report(self.u,self.today)["reference_sessions"],0)

    def test_api_owner_and_confirmation(self):
        r=self.client.post("/api/local-coach/",{"action":"training_followup"},format="json")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r["Cache-Control"],"no-store")
        self.assertEqual(self.client.post("/api/local-coach/",{"action":"training_followup","user":self.v.pk},format="json").status_code,400)
        self.assertEqual(self.client.post("/api/local-coach/",{"action":"review_training_steps","ticket":"x",
            "laps_reviewed":False,"device_context_reviewed":True},format="json").status_code,400)

    @patch("training.learning_review.record_load")
    def test_no_rest_by_absence_or_open_day(self,capture):
        body={"action":"record_learning_duration","confirm":True,"date":str(self.today),"minutes":0}
        with self.assertRaises(InputError):change(self.u,self.today,body)
        self.assertFalse(capture.called)
        day=self.today-timedelta(days=1)
        Activity.objects.create(user=self.u,date=day,title="Ride",minutes=20)
        body["date"]=str(day)
        with self.assertRaises(InputError):change(self.u,self.today,body)
        self.assertFalse(capture.called)

    def test_step_comparison_never_bridges_pause_or_missing(self):
        steps=[{"seconds":10,"target":"power","low":100,"high":150,"intensity":"interval"}]
        series={"local_date":str(self.week),"timer_verified":True,"timer_seconds":10,"elapsed_seconds":10,
                "start_utc_s":100,"timer_intervals":[{"start_utc_s":100,"end_utc_s":110}],
                "summary_timing_evidence":{"laps":[{"start_time":100,"total_timer_time":10,"total_elapsed_time":10}]},
                "records":[{"timestamp_utc_s":101,"power_w":120},{"timestamp_utc_s":102,"power_w":0},{"timestamp_utc_s":103}]}
        timing={"quality":"qualified_observed_windows","cached_grid_agrees":True,"local_date_agrees":True,
                "cross_local_date":False,"lap_status":"summary_agreement"}
        with patch("training.archived_timing.inspect_timing",return_value=timing):
            r=compare_steps(steps,series,self.week)
            self.assertEqual(r["status"],"owner_reviewed_lap_comparison")
            self.assertEqual(r["steps"][0]["coverage_pct"],25)
            self.assertEqual(r["steps"][0]["observed_in_target_pct"],50)
            series["timer_intervals"].append({"start_utc_s":111,"end_utc_s":112})
            self.assertEqual(compare_steps(steps,series,self.week)["status"],"lap_mapping_unavailable")
