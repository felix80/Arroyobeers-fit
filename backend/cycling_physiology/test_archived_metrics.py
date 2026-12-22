import unittest
from cycling_physiology.archived_metrics import measure,power_scenario,hr_scenario,session_rpe


def series(powers,hrs=None,offset=0):
    hrs=[150]*len(powers) if hrs is None else hrs
    return {"timer_seconds":len(powers),"timer_verified":True,
            "records":[{"timestamp_utc_s":i+offset,"power_w":p,"hr_bpm":h}
                       for i,(p,h) in enumerate(zip(powers,hrs))]}


class ArchivedMetricsTests(unittest.TestCase):
    def test_constant_hour_exact(self):
        m=measure(series([200]*3600),[(0,3600)],exact_active=True)
        self.assertAlmostEqual(m["observed_work_kj"],720)
        self.assertAlmostEqual(m["np_observed_w"],200)
        self.assertEqual(m["np_windows_30s"],3571)
        self.assertEqual(m["power_duration_w"]["3600"],200)
        self.assertAlmostEqual(power_scenario(m,200)["tss"],100)
        self.assertTrue(power_scenario(m,200)["exact_active_grid"])
        self.assertAlmostEqual(hr_scenario(m,200)["trimp"],180)

    def test_fourth_power_vs_brute_force(self):
        p=[0,100,200,300,400]*150
        m=measure(series(p),[(0,len(p))])
        expected=(sum((sum(p[i-30:i])/30)**4 for i in range(30,len(p)+1))/(len(p)-29))**.25
        self.assertAlmostEqual(m["np_observed_w"],expected)
        self.assertFalse(power_scenario(m,238)["exact_active_grid"])

    def test_pause_no_bridging(self):
        m=measure(series([200]*1300),[(0,600),(700,1300)])
        self.assertEqual(m["np_windows_30s"],1142)
        self.assertEqual(m["seconds"],1200)
        self.assertNotIn("1200",m["power_duration_w"])
        self.assertAlmostEqual(power_scenario(m,200)["tss"],100/3)

    def test_gap_and_zero_no_extrapolation(self):
        p=[200]*1200
        p[700]=None
        p[800]=0
        m=measure(series(p),[(0,1200)])
        self.assertEqual(m["power_seconds"],1199)
        self.assertAlmostEqual(m["observed_work_kj"],239.6)
        self.assertIsNotNone(m["np_observed_w"])
        self.assertIsNone(power_scenario(m,200))

    def test_short_contiguous_no_np_even_when_total_long(self):
        m=measure(series([200]*900),[(0,300),(301,600),(601,900)])
        self.assertIsNone(m["np_observed_w"])
        self.assertIsNone(power_scenario(m,200))

    def test_hr_boundaries(self):
        h=[99,100,119,120,139,140,159,160,179,180,200]
        m=measure(series([0]*len(h),h),[(0,len(h))])
        self.assertAlmostEqual(hr_scenario(m,200)["trimp"],30/60)
        m=measure(series([0,0],[150,201]),[(0,2)])
        self.assertIsNone(hr_scenario(m,200))
        m=measure(series([0,0],[150,0]),[(0,2)])
        self.assertIsNone(hr_scenario(m,200))

    def test_bad_windows_and_false_exact(self):
        with self.assertRaises(ValueError):
            measure(series([200]*600),[(0,500),(400,600)])
        with self.assertRaises(ValueError):
            measure(series([200]*600),[(0,500)],exact_active=True)

    def test_srpe(self):
        self.assertEqual(session_rpe(60,7),420)
        self.assertEqual(session_rpe(60,0),0)
        self.assertIsNone(session_rpe(60,None))
        self.assertIsNone(session_rpe(60,11))
