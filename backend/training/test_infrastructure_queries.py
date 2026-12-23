from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Activity, Event, FTPRecord


class InfrastructureQueryTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.user=User.objects.create_user(username="infra-rider")
        self.other=User.objects.create_user(username="infra-other")
        self.client=APIClient()
        self.client.force_authenticate(self.user)
        self.today=timezone.localdate()

    def test_activity_page_uses_one_history_query_and_preserves_values(self):
        FTPRecord.objects.create(user=self.user,date=self.today-timedelta(days=5),watts=230)
        FTPRecord.objects.create(user=self.other,date=self.today-timedelta(days=20),watts=500)
        rows=[Activity(user=self.user,title="Synthetic",date=self.today-timedelta(days=1),minutes=60,
                       normalized_power=115) for _ in range(48)]
        rows += [Activity(user=self.user,title="Explicit",date=self.today,minutes=60,normalized_power=120,ftp_at_activity=240),
                 Activity(user=self.user,title="Unknown",date=self.today-timedelta(days=6),minutes=60,normalized_power=115)]
        Activity.objects.bulk_create(rows)
        Activity.objects.create(user=self.other,title="Private",date=self.today,minutes=60)
        for url in ("/api/activities/?offset=0","/api/activities/"):
            with CaptureQueriesContext(connection) as captured:
                response=self.client.get(url)
            self.assertEqual(response.status_code,200)
            result=response.json()
            data=result["activities"] if isinstance(result,dict) else result
            self.assertEqual(len(data),50)
            self.assertEqual(sum("training_ftprecord" in q["sql"] for q in captured),1)
            self.assertNotIn("Private",[r["title"] for r in data])
            self.assertEqual(data[0]["effective_ftp"],240)
            self.assertEqual(data[0]["metrics"]["tss"],25.0)
            self.assertEqual(data[1]["effective_ftp"],230)
            self.assertEqual(data[-1]["effective_ftp"],None)
            self.assertEqual(data[-1]["metrics"]["tss"],None)
            self.assertFalse(any("power_summary" in q["sql"] for q in captured))

    def test_event_list_aggregates_attendance_without_queries_per_event(self):
        for i in range(10):
            event=Event.objects.create(title=f"Synthetic {i}",date=self.today)
            event.participants.add(self.other)
            if i==0:event.participants.add(self.user)
        with CaptureQueriesContext(connection) as captured:
            response=self.client.get("/api/events/")
        self.assertEqual(response.status_code,200)
        result=response.json()
        self.assertEqual(len(result),10)
        self.assertEqual(result[0]["attendance"],2)
        self.assertTrue(result[0]["joined"])
        self.assertEqual(result[1]["attendance"],1)
        self.assertFalse(result[1]["joined"])
        self.assertEqual(sum("training_event_participants" in q["sql"] for q in captured),1)
        # Detail mutations must return updated, not cached annotations.
        result=self.client.post(f"/api/events/{result[1]['id']}/attendance/",{"joined":True},format="json").json()
        self.assertEqual(result["attendance"],2)
        self.assertTrue(result["joined"])
