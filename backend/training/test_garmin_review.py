from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import Activity,ActivitySeries,Workout,DeviceCandidateIdentity

class GarminReviewTests(TestCase):
    def setUp(self):
        users=get_user_model()
        self.a=users.objects.create_user("test-review-a")
        self.b=users.objects.create_user("test-review-b")
        self.api=APIClient();self.api.force_authenticate(self.a)
        self.day=timezone.localdate()-timedelta(days=1)
        self.activity=Activity.objects.create(user=self.a,date=self.day,title="Own",source="garmin",minutes=40)
        self.foreign=Activity.objects.create(user=self.b,date=self.day,title="Foreign",source="garmin",minutes=40)
        self.workout=Workout.objects.create(user=self.a,date=self.day,title="Plan",minutes=45)
    def test_link_candidates_only_own_available_and_explicit(self):
        other=Activity.objects.create(user=self.a,date=self.day,title="Other",source="garmin",minutes=45)
        Workout.objects.create(user=self.a,date=self.day,title="Other plan",minutes=45,linked_activity=other)
        path=f"/api/workouts/{self.workout.pk}/"
        r=self.api.get(path+"link-candidates/").json()
        self.assertEqual([x["id"] for x in r["activities"]],[self.activity.pk])
        self.assertFalse(r["automatic_link"])
        self.assertEqual(self.api.post(path+"link-activity/",{"activity_id":self.foreign.pk},format="json").status_code,400)
        self.assertEqual(self.api.post(path+"link-activity/",{"activity_id":self.activity.pk},format="json").status_code,200)
        self.workout.refresh_from_db()
        self.assertEqual(self.workout.linked_activity_id,self.activity.pk)
        self.assertFalse(self.workout.completed)
        self.assertEqual(self.api.post(path+"link-activity/",{"activity_id":None},format="json").status_code,200)
        self.workout.refresh_from_db();self.assertIsNone(self.workout.linked_activity_id)
    def test_sensor_review_cached_only_and_explicit(self):
        path=f"/api/activities/{self.activity.pk}/sensor-review/"
        self.assertEqual(self.api.get(path,secure=True).json()["status"],"not_archived")
        self.assertEqual(self.api.get(f"/api/activities/{self.foreign.pk}/sensor-review/",secure=True).status_code,404)
        ActivitySeries.objects.create(activity=self.activity,version=1,source_digest="a"*64,payload=b"synthetic",plain_bytes=10,stored_bytes=9)
        token="b"*64
        result={"candidates":{"power":{"status":"single_candidate","tokens":[token]},"hr":{"status":"ambiguous_or_missing","tokens":[]}},
                "coverage":{"power_w":{"observed":100}},"date_agrees":True,"cross_local_date":False}
        with patch("training.garmin_review.load_key",return_value=b"a"*32),patch("training.garmin_review.cached_evidence",return_value=(result,True)) as cache:
            r=self.api.get(path,secure=True).json()
            alias=r["channels"][0]["candidates"][0]["alias"]
            self.assertNotIn(token,str(r));self.assertFalse(r["sample_source_confirmed"])
            self.assertTrue(cache.call_args.kwargs["cached_only"])
            body={"alias":alias,"label":"Potenciómetro","device_type":"power_meter","confirm":False}
            self.assertEqual(self.api.post(path,body,format="json",secure=True).status_code,409)
            body["confirm"]=True
            self.assertEqual(self.api.post(path,body,format="json",secure=True).status_code,200)
            self.assertEqual(DeviceCandidateIdentity.objects.get().user,self.a)
            body["label"]="Different"
            self.assertEqual(self.api.post(path,body,format="json",secure=True).status_code,409)
