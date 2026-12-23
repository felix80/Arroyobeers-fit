from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Competition, Profile, Workout

class AthleteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a=get_user_model().objects.create_user("athlete_a")
        cls.b=get_user_model().objects.create_user("athlete_b")
    def setUp(self):
        self.client=APIClient()
        self.client.force_authenticate(self.a)
        self.today=timezone.localdate()
    def test_unknown_profile_and_partial_update(self):
        self.assertIsNone(self.client.get("/api/profile/").json()["ftp"])
        body={"has_power":False,"has_hr":True,"intensity_preference":"heart_rate","rest_days":[3],"daily_limits":{"0":75,"5":240},"age":40,"weight_kg":"72.5"}
        self.assertEqual(self.client.patch("/api/profile/",body,format="json").status_code,200)
        result=self.client.patch("/api/profile/",{"goals":"MTB"},format="json").json()
        self.assertEqual(result["daily_limits"],{"0":75,"5":240})
        self.assertIsNone(result["ftp"])
        self.assertIsNone(Profile.objects.get(user=self.a).max_hr)
    def test_profile_validation(self):
        for invalid in [{"rest_days":[True]},{"rest_days":[3,3]},{"rest_days":[7]},
                        {"daily_limits":{"7":40}},{"daily_limits":{"0":True}},{"daily_limits":{"0":361}},
                        {"rest_days":[3],"daily_limits":{"3":75}},{"max_hr":100,"resting_hr":110},
                        {"has_power":False,"intensity_preference":"power"},{"age":12}]:
            self.assertEqual(self.client.patch("/api/profile/",invalid,format="json").status_code,400,invalid)
    def test_private_competitions_and_context(self):
        other=Competition.objects.create(user=self.b,title="OTHER_PRIVATE",date=self.today+timedelta(days=2),discipline="road",distance_km=999)
        body={"title":"My race","date":str(self.today+timedelta(days=3)),"discipline":"mtb","distance_km":70,"elevation_m":1500,"priority":"A"}
        r=self.client.post("/api/competitions/",body,format="json")
        self.assertEqual(r.status_code,201,r.data)
        pk=r.json()["id"]
        self.assertEqual(len(self.client.get("/api/competitions/").json()),1)
        for method in ("get","delete"):
            self.assertEqual(getattr(self.client,method)(f"/api/competitions/{other.pk}/").status_code,404)
        self.assertEqual(self.client.patch(f"/api/competitions/{other.pk}/",{"priority":"C"},format="json").status_code,404)
        self.assertEqual(self.client.patch(f"/api/competitions/{pk}/",{"priority":"X"},format="json").status_code,400)
        self.assertEqual(self.client.patch(f"/api/competitions/{pk}/",{"distance_km":-1},format="json").status_code,400)
        self.assertEqual(self.client.patch(f"/api/competitions/{pk}/",{"priority":"B"},format="json").status_code,200)
        context=self.client.post("/api/coach-context/",{"question":"Calendario"},format="json").json()["context"]
        self.assertEqual(context["competitions"][0]["distance_km"],70)
        self.assertEqual(context["competitions"][0]["priority"],"B")
        self.assertNotIn("OTHER_PRIVATE",str(context))
        self.assertNotIn("My race",str(context["competitions"]))
        calendar=self.client.get("/api/performance/").json()["calendar"]
        self.assertEqual(calendar,[{"date":body["date"],"title":"My race","kind":"competition"}])
        self.assertEqual(self.client.delete(f"/api/competitions/{pk}/").status_code,204)
    def test_self_reported_feedback(self):
        w=Workout.objects.create(user=self.a,title="Training",date=self.today,minutes=60)
        other=Workout.objects.create(user=self.b,title="Other",date=self.today,minutes=80,feedback="private feedback")
        self.assertEqual(self.client.patch(f"/api/workouts/{other.pk}/",{"rpe":5},format="json").status_code,404)
        self.assertEqual(self.client.patch(f"/api/workouts/{w.pk}/",{"rpe":11},format="json").status_code,400)
        r=self.client.patch(f"/api/workouts/{w.pk}/",{"rpe":6,"actual_minutes":57,"feedback":"Bien"},format="json")
        self.assertEqual(r.status_code,200,r.data)
        self.assertFalse(r.json()["completed"])
        context=self.client.post("/api/coach-context/",{"question":"Revisar"},format="json").json()["context"]
        self.assertEqual(context["session_feedback"][0]["actual_minutes"],57)
        self.assertEqual(context["session_feedback"][0]["rpe"],6)
        self.assertNotIn("private feedback",str(context))

    def test_explicit_venues_and_modalities(self):
        from training.local_coach import planning_inputs
        p={"has_trainer":True,"daily_limits":{"0":60,"5":120},
           "training_venues":{"0":"indoor","5":"outdoor"},"preferred_discipline":"mtb_marathon"}
        r=self.client.patch("/api/profile/",p,format="json")
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.json()["training_venues"],p["training_venues"])
        self.assertEqual(r.json()["preferred_discipline"],"mtb_marathon")
        self.assertEqual(self.client.patch("/api/profile/",{"has_trainer":False},format="json").status_code,400)
        self.assertEqual(self.client.patch("/api/profile/",{"training_venues":{"3":"unknown"}},format="json").status_code,400)
        self.assertEqual(self.client.patch("/api/profile/",{"goals":"Más continuidad"},format="json").json()["training_venues"],p["training_venues"])
        for i,disc in enumerate(("mtb","mtb_xco","mtb_marathon","gran_fondo","indoor","road")):
            body={"title":"Test","date":str(self.today+timedelta(days=i+1)),"discipline":disc,"priority":"B"}
            r=self.client.post("/api/competitions/",body,format="json")
            self.assertEqual(r.status_code,201,r.data)
            self.assertEqual(r.json()["discipline"],disc)
        snapshot,planning,_,report,_=planning_inputs(self.a,self.today)
        self.assertEqual(snapshot["profile"]["training_venues"],p["training_venues"])
        self.assertEqual([e["discipline"] for e in planning["events"]],["mtb_other","mtb_xco","mtb_marathon","road","indoor","road"])
        self.assertEqual(len(report["phase5_summary_only"]["events"]),6)
        self.client.force_authenticate(self.b)
        self.assertIsNone(self.client.get("/api/profile/").json()["training_venues"])
        self.assertEqual(self.client.get("/api/competitions/").json(),[])
