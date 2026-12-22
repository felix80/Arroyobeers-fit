from datetime import date,timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from cycling_engine import InputError
from .interruption import state,change,weekly_guard
from .models import Activity,TrainingInterruption,Workout,Wellbeing
from .daily_review import daily_review

DAY=date(2026,12,22)


class InterruptionTests(TestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")
        self.c=APIClient();self.c.force_authenticate(self.u)
        cache.clear();self.addCleanup(cache.clear)
    def step(self,action,day=DAY,**kwargs):
        return change(self.u,day,{"action":action,"revision":state(self.u,day)["revision"],"confirm":True,**kwargs})
    def start(self):
        self.step("pause_training")
        return self.step("start_return",conditions_reviewed=True,weekly_cap_minutes=120,session_cap_minutes=45)
    def test_pause_no_workout_mutation_and_isolation(self):
        w=Workout.objects.create(user=self.u,title="Already planned",date=DAY,minutes=60)
        self.step("pause_training")
        self.assertEqual(state(self.u,DAY)["status"],"paused")
        self.assertEqual(state(self.v,DAY)["status"],"normal")
        self.assertTrue(Workout.objects.filter(pk=w.pk,minutes=60).exists())
        self.assertTrue(weekly_guard(self.u,DAY,{},[],[]))
        with patch("django.utils.timezone.localdate",return_value=DAY):
            self.assertEqual(self.c.post("/api/local-coach/",{"action":"prepare_draft"},format="json").json()["status"],"blocked")
            self.assertEqual(self.c.post("/api/local-coach/",{"action":"prepare_daily"},format="json").json()["status"],"blocked")
            self.c.force_authenticate(self.v)
            out=self.c.post("/api/local-coach/",{"action":"interruption_status"},format="json").json()
            self.assertEqual(out["status"],"normal")
    def test_reviewed_return_caps_and_no_auto_clearance(self):
        self.start()
        self.assertEqual(state(self.u,DAY)["status"],"return_review")
        w=[{"title":"Resistencia aeróbica suave","minutes":40}]
        self.assertIsNone(weekly_guard(self.u,DAY,{},w,[]))
        self.assertTrue(weekly_guard(self.u,DAY,{},[{"title":"Resistencia aeróbica suave","minutes":46}],[]))
        self.assertTrue(weekly_guard(self.u,DAY,{},w*4,[]))
        self.assertTrue(weekly_guard(self.u,DAY,{"structure":{"kind":"vo2"}},w,[]))
        self.assertTrue(weekly_guard(self.u,DAY,{},w,w))
        self.assertTrue(weekly_guard(self.u,DAY,{"event_review":{"race_minutes":{"1":60}}},w,[]))
        with self.assertRaises(InputError):self.step("finish_return",conditions_reviewed=True,response_reviewed=True)
        Activity.objects.create(user=self.v,title="Other",date=DAY,minutes=30)
        with self.assertRaises(InputError):self.step("finish_return",day=DAY+timedelta(days=1),conditions_reviewed=True,response_reviewed=True)
        Activity.objects.create(user=self.u,title="Return",date=DAY,minutes=30)
        with self.assertRaises(InputError):self.step("finish_return",conditions_reviewed=True,response_reviewed=True)
        self.step("finish_return",day=DAY+timedelta(days=1),conditions_reviewed=True,response_reviewed=True)
        self.assertEqual(state(self.u,DAY+timedelta(days=1))["status"],"normal")
        self.assertEqual(TrainingInterruption.objects.count(),1)
    def test_stale_and_invalid_caps_rejected(self):
        self.step("pause_training")
        with self.assertRaises(InputError):
            change(self.u,DAY,{"action":"pause_training","revision":"none","confirm":True})
        with self.assertRaises(InputError):
            self.step("start_return",conditions_reviewed=True,weekly_cap_minutes=30,session_cap_minutes=40)
        self.assertEqual(state(self.u,DAY)["status"],"paused")
    def test_daily_subjective_history_owner_scoped(self):
        for i in range(1,29):
            Wellbeing.objects.create(user=self.u,date=DAY-timedelta(days=i),legs=2 if i<=7 else 4)
            Wellbeing.objects.create(user=self.v,date=DAY-timedelta(days=i),legs=5)
        with patch("training.daily_review.current_recovery_report",return_value=None):
            r=daily_review(self.u,DAY)
        self.assertEqual(r["subjective_history"]["legs"]["metrics"]["change"],-2)
        self.assertEqual(r["recovery"]["status"],"no_current_snapshot")
        self.assertIsNone(r["candidate"])
        self.assertFalse(r["automatic_training_decision"])
