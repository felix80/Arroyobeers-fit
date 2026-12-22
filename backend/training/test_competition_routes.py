import base64
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Competition,Activity,Workout
from training.competition_preparation import reviewed_event_hints

def point(lat,lon=0,e=100):
    return f'<trkpt lat="{lat}" lon="{lon}">'+(f'<ele>{e}</ele>' if e is not None else '')+'</trkpt>'

def track(*segments):
    return ("<gpx><trk>"+"".join("<trkseg>"+s+"</trkseg>" for s in segments)+"</trk></gpx>").encode()

class CompetitionRouteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u=get_user_model().objects.create_user("route_a")
        cls.v=get_user_model().objects.create_user("route_b")
    def setUp(self):
        self.today=timezone.localdate()
        self.c=Competition.objects.create(user=self.u,title="Race",date=self.today+timedelta(days=3),discipline="mtb_marathon",distance_km=70)
        self.other=Competition.objects.create(user=self.v,title="Other",date=self.c.date,discipline="road")
        self.api=APIClient();self.api.force_authenticate(self.u)
        self.path=f"/api/competitions/{self.c.pk}/preparation/"
        self.gpx=track(point(42)+point(42.001,e=110)+point(42.002,e=120)+point(42.003,e=130))
    def post(self,body):return self.api.post(self.path,body,format="json")
    def upload(self,raw=None):
        return self.post({"action":"set_route","confirm":True,"gpx_base64":base64.b64encode(raw or self.gpx).decode()})
    def scenario(self,basis="declared"):
        return self.post({"action":"save_scenario","confirm":True,"basis":basis,
                          "inputs":{"speed_kmh":20,"stop_minutes":10,"food_items":None,"start_bottles":2,"refill_stops":1}})
    def test_owner_only_and_no_coordinates_persisted(self):
        p=f"/api/competitions/{self.other.pk}/preparation/"
        self.assertEqual(self.api.get(p).status_code,404)
        self.assertEqual(self.api.post(p,{"action":"remove_route","confirm":True},format="json").status_code,404)
        r=self.upload();self.assertEqual(r.status_code,200,r.data)
        self.assertFalse(r.data["route"]["coordinates_returned"])
        self.assertLess(r.data["route"]["horizontal_distance_km"],1)
        self.c.refresh_from_db()
        self.assertIsNotNone(self.c.route_profile)
        self.assertNotIn("trkpt",str(self.c.route_profile))
        self.assertNotIn("latitude",str(self.c.route_profile))
        self.assertEqual(self.c.distance_km,70)
        self.assertNotIn("route_profile",self.api.get(f"/api/competitions/{self.c.pk}/").data)
        self.assertEqual(self.post({"action":"remove_route","confirm":True}).status_code,200)
        self.c.refresh_from_db();self.assertIsNone(self.c.route_profile)
    def test_scenario_arithmetic_and_staleness(self):
        self.assertEqual(self.upload().status_code,200)
        r=self.scenario();self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.data["scenario"]["calendar_minutes"],220)
        self.assertIsNone(r.data["scenario"]["logistics"]["food_items"])
        self.assertFalse(r.data["scenario"]["physiological_prediction"])
        self.assertEqual(Workout.objects.count(),0)
        e={"races":[{"id":str(self.c.pk)}]}
        self.assertEqual(reviewed_event_hints(self.u,e)["races"][0]["scenario_minutes_hint"],220)
        self.assertEqual(self.api.patch(f"/api/competitions/{self.c.pk}/",{"distance_km":75},format="json").status_code,200)
        r=self.api.get(self.path).data
        self.assertTrue(r["stale_scenario_present"]);self.assertIsNone(r["scenario"])
    def test_scenario_explicit_closed_date_result_and_owner(self):
        self.assertEqual(self.scenario().status_code,200)
        self.assertEqual(self.post({"action":"review_result","confirm":True,"activity_id":1}).status_code,400)
        self.c.refresh_from_db();self.c.date=self.today-timedelta(days=1);self.c.save(update_fields=["date"])
        self.assertEqual(self.scenario().status_code,400)
        a=Activity.objects.create(user=self.u,title="My ride",date=self.c.date,minutes=200,duration_seconds=12060,distance_km=69)
        foreign=Activity.objects.create(user=self.v,title="Other ride",date=self.c.date,minutes=200)
        self.assertEqual(self.post({"action":"review_result","confirm":True,"activity_id":foreign.pk}).status_code,400)
        r=self.post({"action":"review_result","confirm":True,"activity_id":a.pk})
        self.assertEqual(r.status_code,200,r.data);self.assertEqual(r.data["result"]["recorded_timer_minutes"],201)
        self.assertFalse(r.data["result"]["same_course_verified"])
    def test_saved_before_event_compared_after_closed_date(self):
        from unittest.mock import patch
        self.assertEqual(self.scenario().status_code,200)
        a=Activity.objects.create(user=self.u,title="Ride",date=self.c.date,minutes=215,duration_seconds=12900,distance_km=70)
        with patch("django.utils.timezone.localdate",return_value=self.c.date+timedelta(days=1)):
            r=self.post({"action":"review_result","confirm":True,"activity_id":a.pk})
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.data["result"]["scenario_moving_minutes"],210)
        self.assertEqual(r.data["result"]["difference_timer_vs_scenario_minutes"],5)
        self.assertFalse(r.data["result"]["elapsed_time_comparison"])

    def test_bad_gpx_does_not_replace_valid(self):
        self.assertEqual(self.upload().status_code,200)
        self.c.refresh_from_db();old=self.c.route_profile
        self.assertEqual(self.upload(b'<!DOCTYPE gpx [<!ENTITY x "x">]><gpx/>').status_code,400)
        self.c.refresh_from_db();self.assertEqual(old,self.c.route_profile)
        self.assertEqual(self.post({"action":"remove_route","confirm":False}).status_code,400)
