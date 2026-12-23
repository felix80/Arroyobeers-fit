from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from garmin_ingest.timing import reconcile
from training.archived_performance import evidence, summarize, audit_performance
from training.models import Activity, ActivitySeries
from training.test_archived_timing import START

DAY = date(2026,1,15)
A, B, H = "a"*64, "b"*64, "c"*64


def body(power=A, *, hr=H, timing_ok=True, gap=False):
    def info(token):
        return {"candidates":[token] if token else [],"unidentified_messages":0,
                "status":"single_candidate" if token else "ambiguous_or_missing"}
    n=1210
    records=[{"timestamp_utc_s":START+i,"power_w":100,"hr_bpm":120}
             for i in range(n) if not gap or i!=600]
    s={"start_utc_s":START,"elapsed_seconds":n,"timer_seconds":n,
       "timer_verified":timing_ok,"local_date":str(DAY),"timezone":"Europe/Madrid",
       "timer_events":[{"timestamp_utc_s":START,"kind":"start"}]+(
           [{"timestamp_utc_s":START+n,"kind":"stop"}] if timing_ok else []),
       "records":records,"summary_timing_evidence":{}}
    s["timer_grid"]=reconcile(s)
    return {"series":s,"metadata":{"device_candidates":{"power":info(power),"hr":info(hr)},"discipline_candidate":"road"}}


class PerformanceEvidenceTests(SimpleTestCase):
    def test_contiguous_candidate_windows_and_gap(self):
        r=evidence(body(),DAY)
        self.assertTrue(r["eligible"])
        self.assertEqual(r["longest_power_run"],1208)
        self.assertEqual(r["longest_paired_run"],1208)
        self.assertEqual(r["peaks"][1200]["w"],100)
        self.assertNotIn(1200,evidence(body(gap=True),DAY)["peaks"])
        self.assertEqual(evidence(body(hr=None),DAY)["longest_paired_run"],0)

    def test_groups_not_mixed_and_values_opt_in(self):
        a,b,u=[evidence(body(k),DAY) for k in (A,B,None)]
        r=summarize([a,b,u],{A})
        self.assertEqual(r["counts"]["qualified_power_without_unique_candidate"],1)
        self.assertEqual(len(r["candidate_groups"]),2)
        self.assertTrue(r["candidate_groups"][0]["candidate_identity_reviewed"])
        self.assertNotIn("best_observed_w",str(r))
        self.assertNotIn(A,str(r))
        values=summarize([a],set(),include_values=True)
        self.assertEqual(values["candidate_groups"][0]["power_duration"]["1200"]["best_observed_w"],100)

    def test_excludes_invalid_and_overlapping(self):
        a=evidence(body(timing_ok=False),DAY)
        b=evidence(body(),DAY)
        b["overlap"]=True
        r=summarize([a,b],set(),include_values=True)
        self.assertEqual(r["counts"]["excluded_temporal_or_overlap"],2)
        self.assertFalse(r["candidate_groups"])


class PerformanceAuditTests(TestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")

    def add(self,user,day):
        a=Activity.objects.create(user=user,title="Example",date=day,minutes=1,source="garmin")
        ActivitySeries.objects.create(activity=a,source_digest="x",payload=b"x",plain_bytes=1,stored_bytes=1)

    def test_owner_scope_and_closed_date(self):
        self.add(self.u,DAY)
        self.add(self.v,DAY)
        self.add(self.u,date(2026,1,16))
        with patch("training.archived_performance.read_series",return_value=body()) as read:
            r=audit_performance(self.u,b"x"*32,date(2026,1,16))
        self.assertEqual(read.call_count,1)
        self.assertEqual(r["readable"],1)
        self.assertFalse(r["physiological_validation"])
        self.assertFalse(r["source_attribution_confirmed"])

    @override_settings(DEBUG=False)
    def test_consent_required(self):
        with self.assertRaises(CommandError):
            call_command("audit_archived_performance","--as-of","2026-01-16")
