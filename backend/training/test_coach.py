import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from training.models import Activity,FTPRecord,Workout,Event,Profile

class CoachTests(TestCase):
    def setUp(self):
        self.a=get_user_model().objects.create_user("test_a")
        self.b=get_user_model().objects.create_user("test_b")
        self.client=APIClient()
        self.client.force_authenticate(self.a)
        self.today=timezone.localdate()
        self.context="/api/coach-context/"
        self.plan="/api/coach-plan/"
    def session(self,**kwargs):
        return {"date":(self.today+timedelta(days=1)).isoformat(),"title":"Rodillo de ejemplo","minutes":45,"description":"Propuesta de prueba, no una recomendación.",**kwargs}
    def send(self,sessions,confirm=False):
        return self.client.post(self.plan,{"plan":{"sessions":sessions},"confirm":confirm},format="json")
    def test_context_isolated_and_minimized(self):
        Profile.objects.create(user=self.a,ftp=230,availability="Jueves descanso")
        FTPRecord.objects.create(user=self.a,date=self.today,watts=215)
        Activity.objects.create(user=self.a,title="GPS sensitive title",date=self.today,minutes=60,normalized_power=215,garmin_activity_id="123456789",source="garmin")
        Activity.objects.create(user=self.b,title="OTHERUSER",date=self.today,minutes=999,normalized_power=500,ftp_at_activity=500)
        e=Event.objects.create(date=self.today+timedelta(days=5),title="Secret race name",distance_km=70)
        e.participants.add(self.a)
        Event.objects.create(date=self.today+timedelta(days=2),title="Not joined",distance_km=999)
        Workout.objects.create(user=self.b,date=self.today,minutes=200,title="OTHER")
        response=self.client.post(self.context,{"task":"week","question":"Semana","feedback":"Buena disponibilidad"},format="json")
        self.assertEqual(response.status_code,200)
        d=response.json()
        self.assertEqual(d["context"]["profile_ftp_confirmed"],215)
        self.assertEqual(d["context"]["week"]["tss_known"],100)
        self.assertEqual(len(d["context"]["recent_activities"]),1)
        self.assertEqual(d["context"]["planned_sessions"],[])
        self.assertEqual(d["context"]["joined_events"][0]["distance_km"],70)
        self.assertEqual(len(d["context"]["evidence"]),13)
        text=d["prompt"]
        document=json.loads(text)
        self.assertEqual(document["protocol"],"arroyobeers-coach-v1")
        self.assertEqual(document["context"],d["context"])
        self.assertEqual(document["response_format"]["required"],["summary","sessions"])
        self.assertTrue(document["response_format"]["no_external_text"])
        self.assertIn("Devuelve SIEMPRE un único objeto JSON",document["instructions"])
        for private in ["123456789","GPS sensitive title","OTHERUSER","Secret race name","test_a","test_b"]:
            self.assertNotIn(private,text)
        self.assertIn("Jueves descanso",text)
        self.assertIn("Buena disponibilidad",text)
        self.assertIn("https://pubmed.ncbi.nlm.nih.gov/36640771/",text)
    def test_heart_rate_only_context(self):
        Activity.objects.create(user=self.a,title="HR-only",date=self.today,minutes=60,avg_hr=145)
        Activity.objects.create(user=self.a,title="Power-only",date=self.today,minutes=35,normalized_power=200)
        Activity.objects.create(user=self.b,title="private",date=self.today,minutes=100,avg_hr=160)
        response=self.client.post(self.context,{"task":"week","question":"Entreno sin potenciómetro"},format="json")
        self.assertEqual(response.status_code,200)
        d=response.json()
        coverage=d["context"]["intensity_data_coverage"]
        self.assertEqual(coverage["sessions"],2)
        self.assertEqual(coverage["sessions_with_avg_hr"],1)
        self.assertEqual(coverage["sessions_hr_without_power"],1)
        self.assertEqual(coverage["sessions_with_power"],1)
        self.assertIsNone(d["context"]["week"]["tss_known"])
        self.assertIsNone(d["context"]["performance"]["latest_load"]["ctl"])
        self.assertIn("no conviertas TRIMP a TSS",d["prompt"])
        self.assertIn("https://pubmed.ncbi.nlm.nih.gov/28095061/",d["prompt"])

    def test_invalid_queries(self):
        for body in [{"question":"x","task":"unknown"},{"question":"x","task":[]},{"question":"x","feedback":"x"*1001},{"question":""}]:
            self.assertEqual(self.client.post(self.context,body,format="json").status_code,400)
    def test_preview_explicit_confirm_and_idempotence(self):
        rows=[self.session(),self.session(date=(self.today+timedelta(days=3)).isoformat())]
        res=self.send(rows)
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.json()["minutes"],90)
        self.assertEqual(Workout.objects.count(),0)
        res=self.send(rows,True)
        self.assertEqual(res.json(),{"created":2,"existing":0})
        self.assertEqual(Workout.objects.filter(user=self.a).count(),2)
        self.assertEqual(self.send(rows,True).json(),{"created":0,"existing":2})
        self.client.force_authenticate(self.b)
        self.assertEqual(self.send(rows,True).json(),{"created":2,"existing":0})
        self.assertEqual(Workout.objects.filter(user=self.b).count(),2)
    def test_conflict_blocks_entire_import(self):
        w=Workout.objects.create(user=self.a,date=self.today+timedelta(days=1),title="Existing",minutes=40)
        rows=[self.session(),self.session(date=(self.today+timedelta(days=3)).isoformat())]
        self.assertTrue(self.send(rows).json()["has_conflicts"])
        self.assertEqual(self.send(rows,True).status_code,400)
        self.assertEqual(Workout.objects.count(),1)
        w.refresh_from_db()
        self.assertEqual(w.title,"Existing")
    def test_validation(self):
        invalid=[
            [],[self.session(minutes=0)],[self.session(minutes=True)],[self.session(minutes=361)],
            [self.session(date=(self.today-timedelta(days=1)).isoformat())],
            [self.session(date=(self.today+timedelta(days=14)).isoformat())],
            [self.session(),self.session()],
            [self.session(),self.session(date=(self.today+timedelta(days=9)).isoformat())],
            [self.session(user=self.b.pk)],[self.session(completed=True)],
            [self.session(description="")],[self.session(title="a"*151)]
        ]
        for rows in invalid:
            self.assertEqual(self.send(rows,True).status_code,400,rows)
        self.assertEqual(self.client.post(self.plan,{"plan":{"sessions":[self.session()]},"confirm":"true"},format="json").status_code,400)
        self.assertEqual(Workout.objects.count(),0)
    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.send([self.session()],True).status_code,401)
        self.assertEqual(self.client.post(self.context,{"question":"x"},format="json").status_code,401)

class CoachNoteTests(TestCase):
    def setUp(self):
        from training.models import CoachNote
        self.a=get_user_model().objects.create_user("note_a")
        self.b=get_user_model().objects.create_user("note_b")
        self.client=APIClient()
        self.client.force_authenticate(self.a)
        self.note=CoachNote.objects.create(user=self.a,task="review",summary="Selected summary",response="PRIVATE RESPONSE")
        self.other=CoachNote.objects.create(user=self.b,task="week",summary="OTHER SUMMARY")
        self.unselected=CoachNote.objects.create(user=self.a,task="week",summary="UNSELECTED SUMMARY")
        self.url="/api/coach-notes/"
    def context(self,**kwargs):
        return self.client.post("/api/coach-context/",{"question":"Revisión",**kwargs},format="json")
    def test_owner_crud(self):
        self.assertEqual(len(self.client.get(self.url).json()),2)
        r=self.client.post(self.url,{"user":self.b.pk,"task":"adapt","summary":"Nueva nota"},format="json")
        self.assertEqual(r.status_code,201)
        pk=r.json()["id"]
        self.assertEqual(self.client.patch(f"{self.url}{pk}/",{"summary":"Editada"},format="json").status_code,200)
        self.assertEqual(self.client.delete(f"{self.url}{pk}/").status_code,204)
        for method in (self.client.get,self.client.patch,self.client.delete):
            self.assertEqual(method(f"{self.url}{self.other.pk}/").status_code,404)
    def test_selected_summary_only(self):
        r=self.context()
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["context"]["selected_coach_notes"],[])
        r=self.context(history_ids=[self.note.pk])
        self.assertEqual(r.status_code,200)
        self.assertIn("Selected summary",r.json()["prompt"])
        for secret in ("PRIVATE RESPONSE","OTHER SUMMARY","UNSELECTED SUMMARY"):
            self.assertNotIn(secret,r.json()["prompt"])
    def test_invalid_selection(self):
        for ids in (None,"1",[True],[0],[-1],[2**80],[self.note.pk]*2,[1,2,3,4],[self.other.pk],[self.note.pk,self.other.pk]):
            self.assertEqual(self.context(history_ids=ids).status_code,400,ids)
    def test_validation(self):
        for data in ({"task":"bad","summary":"x"},{"task":"review","summary":" "},{"task":"review","summary":"x"*2001},{"task":"review","summary":"x","response":"x"*16001}):
            self.assertEqual(self.client.post(self.url,data,format="json").status_code,400)
