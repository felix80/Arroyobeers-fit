from unittest import TestCase
from .description import describe,subjective_history,joint_indicators,window
from cycling_engine.metrics import InputError

DAY="2026-12-20"


class RecoveryDescriptionTests(TestCase):
    def report(self):
        dates=window(DAY)
        return {"as_of":DAY,"sources":{k:{"status":"parsed_candidate_schema"} for k in ("sleep","hrv","daily")},
                "days":{d:{"sleep":{"status":"observed","metrics":{"sleep_seconds":25200 if i<21 else 21600,"provider_window_confirmed":True}},
                           "hrv":{"status":"observed","metrics":{"overnight_hrv_ms":50 if i<21 else 40,"provider_status":"LOW" if i==27 else "balanced"}},
                           "daily":{"status":"observed","metrics":{"resting_hr_bpm":55 if i<21 else 60}}}
                        for i,d in enumerate(dates)}}

    def test_comparison_requires_explicit_review(self):
        r=describe(self.report(),DAY,False)
        self.assertIsNone(r["metrics"]["hrv"]["change"])
        r=describe(self.report(),DAY,True)
        self.assertEqual(r["metrics"]["hrv"]["change"],-10)
        self.assertEqual(r["metrics"]["sleep"]["change"],-3600)
        self.assertEqual(r["metrics"]["daily"]["change"],5)
        self.assertEqual(r["metrics"]["hrv"]["prior_middle_half"],[50,50])
        self.assertIn("provider_hrv_status_requires_review",r["signals"])
        self.assertTrue(r["not_a_readiness_score"])

    def test_missing_latest_and_unconfirmed_sleep(self):
        report=self.report();last=window(DAY)[-1]
        report["days"][last]["sleep"]["metrics"]["provider_window_confirmed"]=None
        report["days"][last]["hrv"]["metrics"]["overnight_hrv_ms"]=float("nan")
        r=describe(report,DAY,True)
        self.assertFalse(r["coverage"]["sleep"]["comparison_available"])
        self.assertEqual(r["coverage"]["sleep"]["observed_without_confirmed_window"],1)
        self.assertFalse(r["coverage"]["hrv"]["latest_closed_day"])
        self.assertIsNone(r["hrv_trend"]["recent_hrv_change_pct"])
        self.assertTrue(r["coverage"]["daily"]["comparison_available"])

    def test_source_status_fails_closed(self):
        report=self.report();report["sources"]["daily"]["status"]="request_failed"
        self.assertEqual(describe(report,DAY,True)["coverage"]["daily"]["recent"],0)
        with self.assertRaises(InputError):describe(report,DAY,"yes")
        with self.assertRaises(InputError):describe(report,"2026-12-21",True)

    def test_subjective_ordinals_independent(self):
        days=window(DAY)
        rows=[{"date":d,"legs":4 if i<21 else 2,"sleep":4,"motivation":3,"stress":None} for i,d in enumerate(days)]
        rows.append({"date":DAY,"legs":5})
        r=subjective_history(rows,DAY)
        self.assertEqual(r["legs"]["metrics"]["change"],-2)
        self.assertEqual(r["sleep"]["metrics"]["change"],0)
        self.assertIsNone(r["stress"]["metrics"]["change"])
        j=joint_indicators(describe(self.report(),DAY,True),r,{"legs":2})
        self.assertIn("subjective_legs_lower",j["observations"])
        self.assertIn("today_legs_low_report",j["observations"])
        self.assertIsNone(j["readiness_score"])
        self.assertFalse(j["automatic_decision"])
