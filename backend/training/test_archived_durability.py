from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from garmin_ingest.timing import reconcile
from training.archived_durability import work_windows, audit_durability
from training.models import Activity, ActivitySeries
from training.test_archived_performance import body, A
from training.test_archived_timing import START

DAY=date(2026,1,15)


class DurabilityWindows(SimpleTestCase):
    def test_prior_work_excludes_effort_and_boundary(self):
        r=work_windows(body()["series"],durations=(3,),bands=(0,.3,.6))
        self.assertAlmostEqual(r["prefix_core_kj"],120.8)
        self.assertEqual(r["peaks"][(3,0)]["offset"],1)
        self.assertEqual(r["peaks"][(3,1)]["offset"],4)
        self.assertEqual(r["peaks"][(3,1)]["prior_core_kj"],.3)
        self.assertEqual(r["peaks"][(3,2)]["w"],100)

    def test_missing_stops_prior_context(self):
        s=body(gap=True)["series"]
        r=work_windows(s,durations=(300,),bands=(0,30,60))
        self.assertTrue(r["prefix_terminated_by_missing_power"])
        self.assertEqual(r["prefix_core_seconds"],599)
        self.assertNotIn((300,2),r["peaks"])
        s=body()["series"]
        s["records"][100]["power_w"]=None
        self.assertFalse(work_windows(s)["peaks"])

    def test_no_effort_crosses_pause(self):
        s=body()["series"]
        s["timer_events"]=[{"timestamp_utc_s":START,"kind":"start"},{"timestamp_utc_s":START+600,"kind":"stop"},
                           {"timestamp_utc_s":START+610,"kind":"start"},{"timestamp_utc_s":START+1210,"kind":"stop"}]
        s["timer_seconds"]=1200
        s["records"]=[r for r in s["records"] if not START+600<r["timestamp_utc_s"]<START+610]
        s["timer_grid"]=reconcile(s)
        r=work_windows(s,durations=(600,300),bands=(0,50))
        self.assertFalse(r["prefix_terminated_by_missing_power"])
        self.assertEqual(r["prefix_core_seconds"],1196)
        self.assertFalse(any(n==600 for n,_ in r["peaks"]))
        self.assertEqual(r["peaks"][(300,1)]["offset"],611)

    def test_zero_recorded_is_not_missing_but_zero_effort_excluded(self):
        s=body()["series"]
        for row in s["records"]:
            row["power_w"]=0
        r=work_windows(s)
        self.assertFalse(r["prefix_terminated_by_missing_power"])
        self.assertEqual(r["prefix_core_seconds"],1208)
        self.assertEqual(r["prefix_core_kj"],0)
        self.assertFalse(r["peaks"])


class DurabilityAudit(TestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")

    def add(self,user,day,archived=True):
        a=Activity.objects.create(user=user,title="Example",date=day,minutes=1,source="garmin")
        if archived:
            ActivitySeries.objects.create(activity=a,source_digest="x",payload=b"x",plain_bytes=1,stored_bytes=1)

    def test_scope_and_output_gate(self):
        self.add(self.u,DAY)
        self.add(self.v,DAY)
        self.add(self.u,date(2026,1,16))
        with patch("training.archived_durability.read_series",return_value=body()) as read:
            r=audit_durability(self.u,b"x"*32,date(2026,1,16))
            v=audit_durability(self.u,b"x"*32,date(2026,1,16),include_values=True)
        self.assertEqual(read.call_count,2)
        self.assertNotIn("best_observed_w",str(r))
        self.assertEqual(v["candidate_groups"][0]["durations"]["300"]["bands"]["0-500"]["best_observed_w"],100)
        self.assertNotIn(A,str(v))
        self.assertFalse(v["durability_measured"])

    def test_late_candidate_refs_and_no_comparison(self):
        self.add(self.u,DAY)
        b=body()
        s=b["series"]
        n=10000
        s["elapsed_seconds"]=s["timer_seconds"]=n
        s["timer_events"][-1]["timestamp_utc_s"]=START+n
        s["records"]=[{"timestamp_utc_s":START+i,"power_w":250,"hr_bpm":120} for i in range(n)]
        s["timer_grid"]=reconcile(s)
        with patch("training.archived_durability.read_series",return_value=b):
            r=audit_durability(self.u,b"x"*32,date(2026,1,16),include_review_dates=True)
        d=r["candidate_groups"][0]["durations"]["1200"]
        self.assertEqual(d["same_activity_early_and_late"],1)
        ref=d["recent_review_candidates"][0]
        self.assertGreaterEqual(ref["late_prior_core_kj"],1500)
        self.assertGreaterEqual(ref["late_offset_s"],ref["early_offset_s"]+1200)
        self.assertNotIn("loss_pct",str(r))

    @override_settings(DEBUG=False)
    def test_consent_required(self):
        with self.assertRaises(CommandError):
            call_command("audit_archived_durability","--as-of","2026-01-16")
