from datetime import date,timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Activity,Profile,Workout,FTPRecord

class LocalCoachTests(TestCase):
    def setUp(self):
        self.today=date(2026,12,20)
        self.clock=patch("django.utils.timezone.localdate",return_value=self.today)
        self.clock.start();self.addCleanup(self.clock.stop)
        self.user=get_user_model().objects.create_user("cyclist")
        self.other=get_user_model().objects.create_user("other")
        self.client=APIClient();self.client.force_authenticate(self.user)
        self.profile=Profile.objects.create(user=self.user,weekly_hours=6,rest_days=[3],daily_limits={"0":75,"3":0})
        Activity.objects.create(user=self.user,date=self.today-timedelta(days=1),title="mine",minutes=75)
        Activity.objects.create(user=self.other,date=self.today-timedelta(days=1),title="private",minutes=500)
        Activity.objects.create(user=self.user,date=self.today,title="open",minutes=125)
    def post(self,body=None):
        return self.client.post("/api/local-coach/",{} if body is None else body,format="json")
    def test_analysis_owner_scope_and_open_day(self):
        r=self.post();self.assertEqual(r.status_code,200);p=r.json();self.assertEqual(p["status"],"analysis_only")
        w=p["summary"]["windows"]["last_7"];self.assertEqual(w["observed_sessions"],1);self.assertEqual(w["observed_minutes"],75)
        self.assertEqual(p["summary"]["excluded_open_day_sessions"],1)
        self.assertEqual(p["summary"]["archive_coverage"],{"recorded":1,"archived":0,"integrity_verified":False})
        self.assertFalse(w["calendar_complete"]);self.assertFalse(p["prescription_enabled"])
        self.assertFalse(p["historical_calibration_verified"]);self.assertNotIn("tss",str(w))
        self.assertFalse(Workout.objects.exists())
    def test_legacy_client_read_only(self):
        r=self.post({"history_confirmed":True,"ready":True,"confirm":False})
        self.assertEqual(r.json()["status"],"analysis_only");self.assertEqual(r.json()["sessions"],[])
    def test_no_plan_save_or_fallback(self):
        r=self.post({"history_confirmed":True,"ready":True,"confirm":True,"plan":{"sessions":[]}})
        self.assertEqual(r.status_code,409);self.assertFalse(Workout.objects.exists())
    def test_no_client_identity_or_payload(self):
        for body in ({"user_id":self.other.pk},{"snapshot":{}},{"history_confirmed":True,"ready":"true","confirm":False}):
            self.assertEqual(self.post(body).status_code,400)
    def test_setup(self):
        r=self.client.get("/api/local-coach/").json()
        self.assertEqual(r["engine"],"0.50.0");self.assertFalse(r["plan_creation_enabled"])
    def test_unauthenticated(self):
        client=APIClient();self.assertIn(client.post("/api/local-coach/",{},format="json").status_code,(401,403))
    def test_conflicting_context_blocks(self):
        self.profile.daily_limits={"3":75};self.profile.save()
        p=self.post().json();self.assertEqual(p["status"],"blocked");self.assertIsNone(p["summary"])
    def test_historical_ftp_not_promoted(self):
        FTPRecord.objects.create(user=self.user,date=self.today,watts=230)
        r=self.post().json();self.assertFalse(r["historical_calibration_verified"])
        self.assertNotIn("ftp_historical_w",str(r));self.assertNotIn("tss",str(r))
    def test_planner_native_review(self):
        from .models import Competition,Wellbeing
        next_week=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        Competition.objects.create(user=self.user,title="Mine",date=next_week,discipline="mtb",priority="A")
        Competition.objects.create(user=self.other,title="Private",date=next_week+timedelta(days=7),discipline="road",priority="A")
        Wellbeing.objects.create(user=self.user,date=self.today,sleep=4,legs=4,stress=4,motivation=4)
        r=self.post({"action":"review_plan"});self.assertEqual(r.status_code,200)
        p=r.json();self.assertEqual(p["status"],"planning_review")
        self.assertEqual(p["season"][0]["focus"],"competition_review")
        self.assertEqual(p["season"][1]["focus"],"post_event_review")
        self.assertIn("race_duration_unknown",p["blockers"])
        self.assertIn("recent_days_not_verified",p["blockers"])
        self.assertNotIn("wellbeing_incomplete",p["blockers"])
        self.assertNotIn("Private",str(p));self.assertNotIn("Mine",str(p))
        self.assertEqual(p["sessions"],[]);self.assertFalse(p["prescription_enabled"])
        self.assertFalse(Workout.objects.exists())
    def test_planner_respects_existing_own_sessions_and_missing_wellbeing(self):
        start=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        Workout.objects.create(user=self.other,date=start,minutes=300,title="Other")
        p=self.post({"action":"review_plan"}).json()
        self.assertNotIn("existing_session_availability_conflict",p["blockers"])
        self.assertIn("wellbeing_incomplete",p["blockers"])
        Workout.objects.create(user=self.user,date=start,minutes=100,title="Own")
        p=self.post({"action":"review_plan"}).json()
        self.assertIn("existing_session_availability_conflict",p["blockers"])
        self.assertEqual(Workout.objects.count(),2)
    def test_planner_rejects_client_attestation(self):
        self.assertEqual(self.post({"action":"review_plan","verified_days":[]}).status_code,400)
        self.assertEqual(self.post({"action":"review_plan","confirm":True}).status_code,400)
    def test_planner_invalid_context_fails_closed(self):
        self.profile.daily_limits={"3":75};self.profile.save()
        p=self.post({"action":"review_plan"}).json()
        self.assertEqual(p["status"],"blocked");self.assertEqual(p["season"],[])

    def draft_fixture(self):
        from .models import Wellbeing
        # Synthetic duration only; no real user data or device calibration.
        for offset in (3,5,8,10,12,15,17,19):
            Activity.objects.create(user=self.user,date=self.today-timedelta(days=offset),title="Example",minutes=45)
        self.profile.daily_limits={"0":60,"1":60,"2":60,"3":0,"4":60,"5":90,"6":90}
        self.profile.save()
        Wellbeing.objects.create(user=self.user,date=self.today,sleep=4,legs=4,stress=4,motivation=4)
        check=self.post({"action":"prepare_draft"}).json()
        return check,{"action":"preview_draft","ticket":check["ticket"],
                      "confirmed_dates":[d["date"] for d in check["days"]],
                      "calendar_reviewed":True,"efforts_reviewed":True,"load_reviewed":True,"symptoms_none":True}

    def test_self_review_draft_preview_only(self):
        check,body=self.draft_fixture()
        self.assertEqual(len(check["days"]),20)
        self.assertNotIn(str(self.today),body["confirmed_dates"])
        self.assertLess(max(d["minutes"] for d in check["days"]),500)
        response=self.post(body);self.assertEqual(response.status_code,200)
        result=response.json();self.assertEqual(result["status"],"draft_for_human_review")
        self.assertTrue(result["sessions"]);self.assertEqual(result["calendar_source"],"athlete_self_attestation")
        self.assertFalse(result["prescription_enabled"]);self.assertFalse(result["historical_calibration_verified"])
        self.assertFalse(result["automatic_save"]);self.assertEqual(result["plan"]["sessions"],[])
        self.assertFalse(Workout.objects.exists())
        self.assertTrue(all(st["target"]=="open" and st["low"] is None and st["high"] is None for r in result["sessions"] for st in r["steps"]))
        self.assertNotIn("power",str(result["sessions"]))
        self.assertTrue(all(date.fromisoformat(r["date"]).weekday()!=3 for r in result["sessions"]))

    def test_incomplete_review_no_draft(self):
        _,body=self.draft_fixture()
        body["confirmed_dates"].pop();body["symptoms_none"]=False
        p=self.post(body).json();self.assertEqual(p["status"],"blocked")
        self.assertIn("history_not_confirmed",p["blockers"]);self.assertIn("current_symptoms_not_cleared",p["blockers"])
        self.assertEqual(p["sessions"],[])

    def test_draft_ticket_owner_tamper_and_expiry(self):
        _,body=self.draft_fixture()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.post(body).status_code,409)
        self.client.force_authenticate(self.user)
        with patch("django.core.signing.time.time",return_value=0):
            old=self.post({"action":"prepare_draft"}).json()["ticket"]
        with patch("django.core.signing.time.time",return_value=901):
            self.assertEqual(self.post({**body,"ticket":old}).status_code,409)
        self.assertEqual(self.post({**body,"ticket":body["ticket"]+"x"}).status_code,409)

    def test_draft_ticket_invalidated_by_new_data(self):
        _,body=self.draft_fixture()
        Activity.objects.create(user=self.user,date=self.today-timedelta(days=2),title="New",minutes=10)
        self.assertEqual(self.post(body).status_code,409)
        self.assertFalse(Workout.objects.exists())

    def test_draft_ticket_invalidated_by_calendar_edit(self):
        start=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        w=Workout.objects.create(user=self.user,date=start,minutes=30,title="Planned")
        _,body=self.draft_fixture()
        w.title="Changed";w.save()
        self.assertEqual(self.post(body).status_code,409)

    def test_invalid_day_and_payload_rejected(self):
        _,body=self.draft_fixture()
        for change in ({"confirmed_dates":[str(self.today)]},{"confirmed_dates":[body["confirmed_dates"][0]]*2},
                       {"symptoms_none":"true"},{"calibration":{"ftp":300}},{"confirm":True}):
            self.assertEqual(self.post({**body,**change}).status_code,400)
        self.assertEqual(self.post({"action":"prepare_draft","user_id":self.other.pk}).status_code,400)

    def test_competition_and_poor_wellbeing_block_draft(self):
        from .models import Competition,Wellbeing
        _,body=self.draft_fixture()
        next_week=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        Competition.objects.create(user=self.user,title="Example race",date=next_week,discipline="road")
        Wellbeing.objects.filter(user=self.user,date=self.today).update(sleep=1)
        check=self.post({"action":"prepare_draft"}).json()
        p=self.post({**body,"ticket":check["ticket"]}).json()
        self.assertEqual(p["status"],"blocked");self.assertIn("race_duration_unknown",p["blockers"])
        self.assertIn("wellbeing_review_required",p["blockers"])

    def test_target_policy_is_explicit_and_account_scoped(self):
        self.profile.has_power=True
        self.profile.intensity_preference="power"
        FTPRecord.objects.create(user=self.user,date=self.today,watts=238)
        FTPRecord.objects.create(user=self.other,date=self.today,watts=355)
        _,body=self.draft_fixture()
        preview=self.post(body).json()
        basis=preview["basis"]
        self.assertEqual(basis["ftp_record"],{"date":str(self.today),"watts":238})
        self.assertEqual(basis["target_mode"],"rpe_open")
        self.assertFalse(basis["individual_prediction_used"] or basis["garmin_recovery_used"])
        self.assertTrue(all(s["target"]=="open" for w in preview["sessions"] for s in w["steps"]))
        FTPRecord.objects.filter(user=self.user).update(watts=230)
        self.assertEqual(self.post(body).status_code,409)
        body["ticket"]=self.post({"action":"prepare_draft"}).json()["ticket"]
        revised=self.post(body).json()
        self.assertEqual(revised["sessions"],preview["sessions"])
        self.assertEqual(revised["basis"]["ftp_record"]["watts"],230)

    def test_event_budget_signed_and_race_buffer(self):
        from .models import Competition
        race=Competition.objects.create(user=self.user,date=date(2026,12,27),discipline="mtb",title="MTB")
        check,body=self.draft_fixture()
        self.assertEqual(check["event_context"]["races"][0]["id"],str(race.pk))
        self.assertIn("race_duration_unknown",self.post(body).json()["blockers"])
        body["event_review"]={"confirmed":True,"race_minutes":{str(race.pk):45},"cap_minutes":80}
        preview=self.post(body).json()
        self.assertEqual(preview["status"],"draft_for_human_review")
        self.assertEqual(preview["basis"]["budget"]["race_minutes"],45)
        self.assertEqual(preview["draft_minutes"],35)
        self.assertTrue(all(w["date"]<"2026-12-26" for w in preview["sessions"]))
        accept={"action":"accept_scientific_draft","offer":preview["acceptance_offer"],"review":body,"confirm":True}
        body["event_review"]["cap_minutes"]=90
        self.assertEqual(self.post(accept).status_code,409)
        body["event_review"]["cap_minutes"]=80
        self.assertEqual(self.post(accept).json()["status"],"accepted")

    def test_event_limits_and_missing_or_foreign_durations(self):
        from .models import Competition
        race=Competition.objects.create(user=self.user,date=date(2026,12,27),discipline="mtb",title="MTB")
        _,body=self.draft_fixture()
        for bad in [{},{"99999":45},{str(race.pk):True},{str(race.pk):-1}]:
            self.assertEqual(self.post(dict(body,event_review={"confirmed":True,"race_minutes":bad,"cap_minutes":60})).status_code,400)
        for minutes,cap,code in [(100,240,"race_availability_requires_review"),(40,50,"no_remaining_budget")]:
            result=self.post(dict(body,event_review={"confirmed":True,"race_minutes":{str(race.pk):minutes},"cap_minutes":cap})).json()
            self.assertIn(code,result["blockers"])
            self.assertFalse(result.get("can_accept"))

    def test_taper_and_return_require_review_and_respect_symptoms(self):
        from .models import Competition
        race=Competition.objects.create(user=self.user,date=date(2027,1,17),priority="A",discipline="road",title="A")
        check,body=self.draft_fixture()
        self.assertEqual(check["event_context"]["focus"],"taper_review")
        body["event_review"]={"confirmed":True,"race_minutes":{},"cap_minutes":60}
        self.assertLessEqual(self.post(body).json()["draft_minutes"],60)
        race.date=self.today
        race.save()
        self.assertEqual(self.post(body).status_code,409)
        check=self.post({"action":"prepare_draft"}).json()
        body["ticket"]=check["ticket"]
        self.assertEqual(check["event_context"]["focus"],"post_event_review")
        self.assertTrue(all(w["title"]=="Recuperación suave" for w in self.post(body).json()["sessions"]))
        body["symptoms_none"]=False
        self.assertIn("current_symptoms_not_cleared",self.post(body).json()["blockers"])

    def test_selected_targets(self):
        from .models import HRThresholdRecord
        self.profile.has_power=self.profile.has_hr=True
        FTPRecord.objects.create(user=self.user,date=self.today,watts=238)
        HRThresholdRecord.objects.create(user=self.user,date=self.today,vt1_bpm=135,vt2_bpm=165)
        _,body=self.draft_fixture()
        Activity.objects.filter(user=self.user).update(minutes=65)
        body["ticket"]=self.post({"action":"prepare_draft"}).json()["ticket"]
        for mode,kind in [("hr","easy"),("power","tempo"),("power","threshold"),("power","vo2"),("power","deload")]:
            body["structure"]=dict(mode=mode,kind=kind,confirmed=True)
            data=self.post(body).json()
            self.assertTrue(data["can_accept"],data)
            self.assertEqual(data["basis"]["target_mode"],mode)
            for w in data["sessions"]:
                self.assertEqual(sum(s["seconds"] for s in w["steps"]),w["minutes"]*60)
                if mode=="hr":self.assertEqual(w["steps"][1]["high"],134)
        accept=dict(action="accept_scientific_draft",offer=data["acceptance_offer"],review=body,confirm=True)
        self.assertEqual(self.post(accept).status_code,200)
        self.assertEqual(Workout.objects.first().steps[0]["low"],107)

    def test_new_library_and_daily_contract(self):
        from .daily_acceptance import _check_session
        from .workout_fit import validate_steps
        from .models import Wellbeing
        self.profile.has_power=True
        self.profile.experience="advanced"
        FTPRecord.objects.create(user=self.user,date=self.today,watts=238)
        _,body=self.draft_fixture()
        Activity.objects.filter(user=self.user).update(minutes=65)
        check=self.post({"action":"prepare_draft"}).json()
        self.assertEqual(len(check["structure_options"]["library"]),12)
        self.assertIn("sprint",check["structure_options"]["mode_choices"]["open"])
        body["ticket"]=check["ticket"]
        for mode,kind,title,role in (
            ("open","sprint","Aceleraciones controladas","hard"),
            ("power","anaerobic","Intervalos cortos sobre FTP","hard"),
            ("power","sweet_spot","Sweet spot","hard"),
            ("power","evaluation","Evaluación submáxima","endurance"),
            ("open","cadence","Técnica de cadencia","endurance")):
            body["structure"]=dict(mode=mode,kind=kind,confirmed=True)
            data=self.post(body).json()
            self.assertTrue(data["can_accept"],data)
            special=[r for r in data["sessions"] if r["title"]==title]
            self.assertEqual(len(special),1)
            row=special[0]
            validate_steps(row["steps"],row["minutes"],allow_empty=False)
            _check_session(dict(row,id="1"),role)
            if kind=="sprint":
                self.assertEqual([s["seconds"] for s in row["steps"] if s["intensity"]=="interval"],[8,8])
                self.assertTrue(all(s["target"]=="open" for s in row["steps"]))
            if kind=="evaluation":self.assertEqual(row["steps"][1]["seconds"],1200)
        Wellbeing.objects.filter(user=self.user).update(sleep=3)
        check=self.post({"action":"prepare_draft"}).json()
        self.assertEqual(set(check["structure_options"]["choices"]),{"easy","deload"})
        body["ticket"]=check["ticket"]
        body["structure"]=dict(mode="open",kind="sprint",confirmed=True)
        self.assertEqual(self.post(body).status_code,400)
        self.assertFalse(Workout.objects.exists())

    def test_context_and_structured_fit(self):
        from unittest.mock import patch
        from io import BytesIO
        import fitdecode
        from .structured import weekly_context
        from .workout_fit import encode_workout
        recent=[dict(date=str(self.today-timedelta(days=i)),sleep_seconds=28800,overnight_hrv_ms=45) for i in range(7,0,-1)]
        with patch("training.garmin_wellness.recovery_status",return_value=dict(status="observations",recent=recent)):
            self.assertIn("8.0",weekly_context(self.user,self.today)[0])
        with patch("training.garmin_wellness.recovery_status",return_value=dict(status="stale_observations",recent=recent)):
            self.assertEqual(weekly_context(self.user,self.today),[])
        self.profile.has_power=True
        FTPRecord.objects.create(user=self.user,date=self.today,watts=238)
        _,body=self.draft_fixture()
        Activity.objects.filter(user=self.user).update(minutes=65)
        body["ticket"]=self.post({"action":"prepare_draft"}).json()["ticket"]
        body["structure"]=dict(mode="power",kind="tempo",confirmed=True)
        preview=self.post(body).json()
        accept=dict(action="accept_scientific_draft",offer=preview["acceptance_offer"],review=body,confirm=True)
        self.assertEqual(self.post(accept).status_code,200)
        workout=Workout.objects.get(title="Tempo")
        data,_=encode_workout(workout)
        with fitdecode.FitReader(BytesIO(data)) as reader:
            steps=[m for m in reader if isinstance(m,fitdecode.FitDataMessage) and m.name=="workout_step"]
        self.assertEqual(len(steps),len(workout.steps))
        self.assertEqual(sum(s["intensity"]=="interval" for s in workout.steps),2)

    def test_progression_requires_matching_link_and_feedback(self):
        from .structured import progression
        a=Activity.objects.get(user=self.user,title="mine")
        w=Workout.objects.create(user=self.user,title="Tempo",date=a.date,minutes=60,
            steps=[dict(intensity="interval",target="power")],completed=True,linked_activity=a,rpe=8)
        self.assertFalse(progression(self.user,self.today,"tempo"))
        w.rpe=6
        w.save()
        self.assertFalse(progression(self.user,self.today,"tempo"))
        w.steps=[dict(seconds=240,intensity="interval",target="power",low=181,high=202),
                 dict(seconds=3360,intensity="active",target="open",low=None,high=None)]
        w.save()
        self.assertTrue(progression(self.user,self.today,"tempo"))
        self.assertFalse(progression(self.user,self.today,"threshold"))
        w.completed=False
        w.save()
        self.assertFalse(progression(self.user,self.today,"tempo"))

    def test_preferred_sensor_and_december_week(self):
        from .structured import options,structure
        today=date(2026,12,22)
        snapshot=dict(profile=dict(intensity_preference="power",has_power=True,has_hr=True),
            competitions=[],ftp_history=[dict(date="2026-12-01",watts=238)],
            hr_history=[dict(date="2026-12-01",vt1_bpm=139,vt2_bpm=167)])
        self.assertEqual(options(snapshot,today)["suggested"],"power/easy")
        snapshot["ftp_history"][0]["date"]="2026-01-01"
        self.assertEqual(options(snapshot,today)["suggested"],"open")
        snapshot["profile"]["intensity_preference"]="heart_rate"
        self.assertEqual(options(snapshot,today)["suggested"],"hr/easy")
        rows=[dict(date=str(date(2026,12,28)+timedelta(days=i)),minutes=m)
              for i,m in [(0,40),(2,40),(5,108),(6,105)]]
        basis={"focus":"taper_review"}
        body=dict(structure=dict(mode="hr",kind="deload",confirmed=True))
        result=structure(snapshot,today,body,basis,rows)
        self.assertEqual([w["minutes"] for w in result],[30,30,45,45])
        self.assertEqual(basis["original_minutes"],293)
        self.assertEqual(basis["planned_minutes"],150)
        self.assertEqual(result[0]["steps"][1]["high"],138)
        body["structure"]["kind"]="easy"
        result=structure(snapshot,today,body,basis,rows)
        self.assertEqual([w["title"]=="Recuperación suave" for w in result],[False,False,False,True])

    def test_suggested_mtb_interval_and_recovery(self):
        from .models import Competition,Wellbeing
        self.profile.has_power=True
        self.profile.intensity_preference="power"
        FTPRecord.objects.create(user=self.user,date=self.today,watts=238)
        Competition.objects.create(user=self.user,title="A",discipline="mtb",date=date(2027,1,24),priority="A")
        check,_=self.draft_fixture()
        self.assertEqual(check["structure_options"]["suggested"],"power/easy")
        a=Activity.objects.get(user=self.user,title="mine")
        Workout.objects.create(user=self.user,title="VO₂max",date=a.date,minutes=60,
            steps=[dict(seconds=120,intensity="interval",target="power",low=250,high=262),
                   dict(seconds=3480,intensity="active",target="open",low=None,high=None)],
            completed=True,linked_activity=a,rpe=6)
        def suggested():
            return self.post({"action":"prepare_draft"}).json()["structure_options"]["suggested"]
        self.assertEqual(suggested(),"power/vo2")
        Wellbeing.objects.filter(user=self.user).update(sleep=3,legs=3)
        self.assertEqual(suggested(),"power/deload")

    def test_confirm_profile_only_for_easy_and_secondary_race(self):
        from .models import Competition
        self.profile.ftp=238
        self.profile.has_power=True
        self.profile.intensity_preference="power"
        Competition.objects.create(user=self.user,title="Race1",date=date(2027,1,24),
            discipline="mtb",distance_km=60,elevation_m=1000,priority="B")
        check,body=self.draft_fixture()
        options=check["structure_options"]
        self.assertIn("Secundaria",options["horizon"])
        self.assertEqual(options["suggested"],"power/easy")
        self.assertEqual(options["references"]["power"]["source"],"profile")
        self.assertNotIn("tempo",options["choices"])
        body["structure"]=dict(mode="power",kind="tempo",confirmed=True)
        self.assertEqual(self.post(body).status_code,400)
        body["structure"]["kind"]="easy"
        result=self.post(body).json()
        self.assertTrue(result["can_accept"],result)
        self.assertEqual(result["sessions"][0]["steps"][1]["low"],131)
        self.assertIn("1000",str(result["sessions"]))
        self.assertFalse(FTPRecord.objects.exists())
        self.profile.ftp=250
        self.profile.save()
        self.assertEqual(self.post(body).status_code,409)

    def test_open_deload_and_distribution_no_sensor(self):
        _,body=self.draft_fixture()
        regular=self.post(body).json()
        self.assertTrue(regular["can_accept"])
        body["structure"]=dict(mode="open",kind="deload",confirmed=True)
        result=self.post(body).json()
        self.assertTrue(result["can_accept"],result)
        self.assertLess(result["draft_minutes"],regular["draft_minutes"])
        self.assertTrue(all(w["title"]=="Recuperación suave" and w["minutes"]<=45 for w in result["sessions"]))
        summary=result["basis"]["planned_distribution"]
        self.assertEqual(summary["draft_seconds"],result["draft_minutes"]*60)
        self.assertEqual(summary["interval_seconds"],0)
        self.assertFalse(summary["actual_intensity_assessed"])
        self.assertEqual(summary["draft_seconds"],summary["recovery_seconds"]+summary["other_draft_seconds"])
        self.assertTrue(all(s["target"]=="open" for w in result["sessions"] for s in w["steps"]))
        self.assertFalse(Workout.objects.exists())

    def test_same_day_competitions_do_not_silently_double_budget(self):
        from .models import Competition
        start=self.today-timedelta(days=self.today.weekday())+timedelta(days=7)
        races=[Competition.objects.create(user=self.user,title="Race",discipline="mtb",date=start,priority=p) for p in ("A","B")]
        _,body=self.draft_fixture()
        body["event_review"]={"confirmed":True,"race_minutes":{str(r.pk):30 for r in races},"cap_minutes":180}
        p=self.post(body).json()
        self.assertIn("multiple_races_same_day",p["blockers"])
        self.assertFalse(p["sessions"])
