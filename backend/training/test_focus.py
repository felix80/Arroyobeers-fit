from datetime import date, timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Activity, Competition, Profile, Workout

class FocusTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("focus")
        self.other = get_user_model().objects.create_user("other")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.today = date(2026, 12, 19)
        self.clock = patch("django.utils.timezone.localdate", return_value=self.today)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_calendar_boundaries_warnings_and_goal_privacy(self):
        Profile.objects.create(user=self.user, weekly_hours=7, rest_days=[3], daily_limits={"0":75})
        for day, minutes, completed in [(14,45,True),(17,70,False),(19,60,False),(20,90,True),(21,50,False),(21,40,False),(27,60,False),(28,120,False)]:
            Workout.objects.create(user=self.user,date=self.today.replace(day=day),title="plan",
                                   minutes=minutes,completed=completed,rpe=5 if day==14 else None)
        Workout.objects.create(user=self.other,date=self.today,title="private",minutes=999)
        for day, priority, title, user in [(18,"A","past",self.user),(19,"B","today race",self.user),(26,"A","main race",self.user),(19,"A","secret race",self.other)]:
            Competition.objects.create(user=user,date=self.today.replace(day=day),priority=priority,title=title,discipline="mtb")
        result=self.client.get("/api/dashboard/").json()["training_focus"]
        self.assertEqual(result["next_goal"]["title"],"today race")
        self.assertEqual(result["next_goal"]["days_remaining"],0)
        self.assertEqual(result["main_goal"]["title"],"main race")
        current=result["current_week"]
        self.assertEqual((current["start"],current["end"]),("2026-12-14","2026-12-20"))
        self.assertEqual((current["due_sessions"],current["confirmed_completed"],current["feedback_sessions"]),(3,1,1))
        self.assertEqual(current["days"][3]["warnings"],["rest_day"])
        upcoming=result["next_week"]
        self.assertEqual(upcoming["planned_minutes"],150)
        self.assertEqual(upcoming["days"][0]["warnings"],["daily_limit"])
        self.assertEqual(upcoming["due_sessions"],0)
        coach=self.client.post("/api/coach-context/",{"task":"adapt","question":"next week"},format="json").json()
        self.assertEqual(coach["context"]["training_focus"]["next_week"],upcoming)
        self.assertNotIn("title",coach["context"]["training_focus"]["next_goal"])
        self.assertNotIn("secret race",coach["prompt"])

    def test_observed_records_rolling_bounds_missing_and_ties(self):
        for offset, watts, user in [(0,200,self.user),(29,200,self.user),(30,300,self.user),
                                  (89,350,self.user),(90,400,self.user),(364,450,self.user),
                                  (365,900,self.user),(-1,900,self.user),(0,999,self.other)]:
            Activity.objects.create(user=user,date=self.today-timedelta(days=offset),title="private activity",
                                    minutes=60,power_summary={"samples":5,"best":{"5":watts}})
        Activity.objects.create(user=self.user,date=self.today,title="no power",minutes=10)
        result=self.client.get("/api/performance/?days=30").json()["observed_records"]["windows"]
        self.assertEqual([w["curve"][0]["watts"] for w in result],[200,350,450])
        self.assertEqual(result[0]["curve"][0]["date"],str(self.today))
        self.assertEqual((result[0]["sessions_with_best"], result[0]["sessions"]),(2,3))
        self.assertIsNone(result[2]["curve"][1]["watts"])
        self.client.force_authenticate(get_user_model().objects.create_user("empty"))
        empty=self.client.get("/api/performance/").json()["observed_records"]["windows"]
        self.assertTrue(all(w["curve"][0]["watts"] is None for w in empty))
