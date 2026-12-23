from datetime import date
import unittest
from cycling_engine import InputError
from cycling_planner.planner import session
from cycling_library.catalog import CATALOG, DRAFT_HARD, eligible_modes, interval_steps, library, workout_kinds

class CatalogTests(unittest.TestCase):
    def test_all_families_roles(self):
        items=library()
        self.assertEqual(len(items),12)
        self.assertEqual(len(workout_kinds()),12)
        self.assertTrue(all(i["requires_review"] and not i["physiologically_validated"] for i in items))

    def test_sensor_reference_and_experience_gates(self):
        advanced={"experience":"advanced"}
        r={"power":{"watts":238,"date":"2026-12-22"},"hr":{"vt1_bpm":139}}
        choices=eligible_modes(advanced,r)
        self.assertEqual(set(choices["power"]) & DRAFT_HARD,DRAFT_HARD-{"sprint"})
        self.assertEqual(set(choices["hr"]) & DRAFT_HARD,set())
        self.assertIn("sprint",choices["open"])
        self.assertNotIn("evaluation",choices["hr"])
        for kinds in eligible_modes({"experience":"beginner"},r).values():
            self.assertFalse(set(kinds)&DRAFT_HARD)
        self.assertNotIn("anaerobic",eligible_modes({"experience":"intermediate"},r)["power"])
        no_date=eligible_modes(advanced,{"power":{"watts":238,"date":None}})
        self.assertFalse(set(no_date["power"])&DRAFT_HARD)
        self.assertNotIn("evaluation",no_date["power"])

    def test_timing_and_bounded_dose(self):
        for kind in DRAFT_HARD:
            for minutes in (50,51,60,90,180):
                for fragmented in (False,True):
                    for evidence in (None,{"total_seconds":960,"longest_seconds":480},
                                    {"total_seconds":60,"longest_seconds":30}):
                        mode="open" if kind=="sprint" else "power"
                        item=session(date(2026,12,28),minutes,"endurance",
                                     {"mode":mode,"ftp_w":238})
                        steps,dose=interval_steps(item,kind,238,fragmented=fragmented,evidence=evidence)
                        work=[s for s in steps if s["intensity"]=="interval"]
                        self.assertEqual(sum(s["seconds"] for s in steps),minutes*60)
                        self.assertTrue(all(s["seconds"]>0 for s in steps))
                        self.assertEqual(sum(s["seconds"] for s in work),dose["interval_seconds"])
                        self.assertTrue(all(s["target"]==mode for s in work))
                        if evidence:
                            self.assertLessEqual(dose["interval_seconds"],evidence["total_seconds"])
                            self.assertLessEqual(dose["work_seconds"],evidence["longest_seconds"])
                        else:self.assertLessEqual(dose["repeats"],2)
                        self.assertFalse(dose["real_interval_compliance_verified"])

    def test_no_date_no_watts(self):
        item=session(date(2026,12,28),50,"endurance",{"mode":"rpe_open","ftp_w":None})
        with self.assertRaises(InputError):interval_steps(item,"tempo",None)
        steps,dose=interval_steps(item,"sprint",None)
        self.assertEqual(dose["work_seconds"],8)
        self.assertEqual(dose["rest_seconds"],180)
        self.assertTrue(all(s["target"]=="open" for s in steps))
