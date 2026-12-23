from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase,SimpleTestCase
from django.core.management import call_command
from django.core.management.base import CommandError
from training.models import Activity,ActivitySeries,FTPRecord,HRThresholdRecord
from training.device_audit import alias
from training.physiology_review import qualified_session,window_power,reference_status,review
from training.test_archived_performance import body,A,B,DAY
from garmin_ingest.timing import reconcile


class WindowTests(SimpleTestCase):
    def test_strict_interior_missing_and_zero(self):
        s=body()["series"]
        self.assertEqual(window_power(s,1,120),100)
        with self.assertRaises(ValueError):
            window_power(s,0,120)
        s["records"][1]["power_w"]=0
        self.assertAlmostEqual(window_power(s,1,120),100*119/120)
        s["records"][1]["power_w"]=None
        with self.assertRaises(ValueError):
            window_power(s,1,120)
        with self.assertRaises(ValueError):
            window_power(body(gap=True)["series"],500,300)
        with self.assertRaises(ValueError):
            window_power(s,1,True)


class ReviewTests(TestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")
        self.a=self.add(self.u,DAY)
        self.add(self.v,DAY)

    def add(self,user,day):
        a=Activity.objects.create(user=user,title="Example",date=day,minutes=20,source="garmin")
        ActivitySeries.objects.create(activity=a,source_digest="x",payload=b"x",plain_bytes=1,stored_bytes=1)
        return a

    def test_owner_scope_and_candidate(self):
        with patch("training.physiology_review.read_series",return_value=body()) as read:
            self.assertEqual(qualified_session(self.u,b"x"*32,DAY,alias("power",A))[1],A)
            read.assert_called_once_with(self.u.pk,self.a.pk,b"x"*32)
            with self.assertRaises(ValueError):
                qualified_session(self.u,b"x"*32,DAY,alias("power",B))
        with patch("training.physiology_review.read_series",return_value=body(timing_ok=False)):
            with self.assertRaises(ValueError):
                qualified_session(self.u,b"x"*32,DAY,alias("power",A))

    def test_duplicate_and_overlap(self):
        self.add(self.u,DAY+timedelta(days=1))
        with patch("training.physiology_review.read_series",return_value=body()):
            with self.assertRaises(ValueError):
                qualified_session(self.u,b"x"*32,DAY,alias("power",A))
        self.add(self.u,DAY)
        with patch("training.physiology_review.read_series") as read:
            with self.assertRaises(ValueError):
                qualified_session(self.u,b"x"*32,DAY,alias("power",A))
            read.assert_not_called()

    def test_cp_reads_selected_windows(self):
        tests=[]
        sources={}
        for i,n in enumerate((180,360,600)):
            day=DAY+timedelta(days=i*3)
            row=self.a if i==0 else self.add(self.u,day)
            b=body(); s=b["series"]; shift=i*3*86400
            s["start_utc_s"]+=shift; s["local_date"]=day.isoformat()
            for e in s["timer_events"]:
                e["timestamp_utc_s"]+=shift
            for record in s["records"]:
                record["timestamp_utc_s"]+=shift; record["power_w"]=220+18000/n
            s["timer_grid"]=reconcile(s)
            sources[row.pk]=b
            tests.append({"date":day.isoformat(),"duration_s":n,"session_offset_s":1,
                          "maximal_protocol_completed":True,"sensor_and_conditions_reviewed":True})
        data={"kind":"critical_power","power_candidate":alias("power",A),"protocol_reviewed":True,"tests":tests}
        with patch("training.physiology_review.read_series",side_effect=lambda u,p,k:sources[p]) as read:
            result=review(self.u,b"x"*32,DAY+timedelta(days=10),data)
            self.assertEqual(result["status"],"experimental_reviewed_fit")
            self.assertEqual(result["cp_w"],220)
            self.assertEqual(result["w_prime_j"],18000)
            self.assertFalse(result["persisted"])
            self.assertEqual(read.call_count,3)
            self.assertFalse(FTPRecord.objects.exists())
            self.assertNotIn(A,str(result))
            tests[0]["maximal_protocol_completed"]=False
            with self.assertRaises(ValueError):
                review(self.u,b"x"*32,DAY+timedelta(days=10),data)

    def test_durability_pair_requires_review_and_matching_offsets(self):
        from training.archived_durability import work_windows
        b=body(); s=b["series"]; start=s["start_utc_s"]
        s["elapsed_seconds"]=s["timer_seconds"]=4500
        s["timer_events"][-1]["timestamp_utc_s"]=start+4500
        s["records"]=[{"timestamp_utc_s":start+i,"power_w":500 if i<3300 else 400,"hr_bpm":140}
                      for i in range(4500)]
        s["timer_grid"]=reconcile(s)
        peaks=work_windows(s)["peaks"]
        early,late=peaks[(300,0)],peaks[(300,3)]
        data={"kind":"durability","date":DAY.isoformat(),"power_candidate":alias("power",A),
              "duration_s":300,"early_offset_s":early["offset"],"late_offset_s":late["offset"],
              "efforts_comparable_reviewed":True,"early_condition_reviewed":True,
              "sensor_and_conditions_reviewed":True}
        with patch("training.physiology_review.read_series",return_value=b):
            r=review(self.u,b"x"*32,DAY+timedelta(days=1),data)
            self.assertEqual(r["status"],"owner_reviewed_pair_descriptive")
            self.assertFalse(r["automatic_decision"])
            self.assertTrue(r["metrics"]["prior_work_is_observed_core_only"])
            data["late_offset_s"]+=1
            with self.assertRaises(ValueError):
                review(self.u,b"x"*32,DAY+timedelta(days=1),data)

    def test_references_are_declarations(self):
        FTPRecord.objects.create(user=self.v,date=DAY,watts=300)
        FTPRecord.objects.create(user=self.u,date=DAY,watts=238)
        FTPRecord.objects.create(user=self.u,date=DAY+timedelta(days=300),watts=250)
        HRThresholdRecord.objects.create(user=self.u,date=DAY,vt1_bpm=139,vt2_bpm=168)
        r=reference_status(self.u,DAY+timedelta(days=181))
        self.assertEqual(r["ftp"]["watts"],238)
        self.assertEqual(r["ftp"]["status"],"declared_stale")
        self.assertFalse(r["device_specific_validation"])
        self.assertEqual(r["hr_thresholds"]["vt1_bpm"],139)

    def test_consent_required(self):
        with self.assertRaises(CommandError):
            call_command("review_physiological_tests",username=self.u.username)
