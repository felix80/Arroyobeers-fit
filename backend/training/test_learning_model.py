import copy,json,unittest
from datetime import date,timedelta
from pathlib import Path
from cycling_learning import evaluate_individual
from cycling_learning.model import feature,parse,fit,predict,MIN_TRAIN
from cycling_learning.simulation import fixture,DAY
from cycling_engine.metrics import InputError

def run(p=None,**kw):
    opts={"training_owner_id":1,"consented":True};opts.update(kw)
    return evaluate_individual(p or fixture(),1,**opts)

class LearningTests(unittest.TestCase):
    def test_signal(self):
        r=run();self.assertEqual(r["status"],"experimental_estimate_available");self.assertFalse(r["automatic_training_decision"])
        v=r["validation"];self.assertTrue(v["better_than_all_baselines_under_operational_rule"])
        self.assertLess(v["mae_model"],v["mae_historical_median"])
        self.assertTrue(r["experimental_estimate"]["not_a_prediction_interval"])
    def test_constant(self):
        r=run(fixture(kind="constant"));self.assertEqual(r["status"],"baseline_not_beaten");self.assertIsNone(r["experimental_estimate"])
    def test_noise_control(self):
        r=run(fixture(kind="noise"));self.assertEqual(r["status"],"baseline_not_beaten");self.assertIsNone(r["experimental_estimate"])
    def test_short(self):
        r=run(fixture(n=45));self.assertEqual(r["status"],"insufficient_evidence");self.assertIsNone(r["experimental_estimate"])
    def test_owner(self):
        with self.assertRaises(InputError):run(training_owner_id=2)
        p=fixture();p["owner_id"]=2
        with self.assertRaises(InputError):run(p)
    def test_consent(self):
        with self.assertRaises(InputError):run(consented=False)
    def test_review(self):
        p=fixture();p["context_reviewed"]=False;r=run(p)
        self.assertIn("comparability_or_availability_not_reviewed",r["reasons"]);self.assertIsNone(r["validation"])
    def test_availability_review(self):
        p=fixture();p["availability_reviewed"]=False;self.assertIsNone(run(p)["validation"])
    def test_origin(self):
        p=fixture();p["origin"]="historical_reconstructed";r=run(p)
        self.assertEqual(r["status"],"retrospective_model_candidate");self.assertIsNone(r["experimental_estimate"])
    def test_archive(self):
        p=fixture();p["origin"]="timestamped_archive";self.assertEqual(run(p)["status"],"experimental_estimate_available")
    def test_duplicate(self):
        p=fixture();p["loads"].append(p["loads"][-1])
        with self.assertRaises(InputError):run(p)
    def test_duplicate_outcome(self):
        p=fixture();p["outcomes"].append(p["outcomes"][-1])
        with self.assertRaises(InputError):run(p)
    def test_unknown_not_zero(self):
        p=fixture();p["loads"][-1].update(status="unknown",value=None);r=run(p)
        self.assertIn("current_features_missing_or_stale",r["reasons"]);self.assertIsNone(r["experimental_estimate"])
    def test_unknown_with_zero_rejected(self):
        p=fixture();p["loads"][-1].update(status="unknown",value=0)
        with self.assertRaises(InputError):run(p)
    def test_rest_nonzero(self):
        p=fixture();p["loads"][-1].update(status="rest",value=1)
        with self.assertRaises(InputError):run(p)
    def test_missing_day(self):
        p=fixture();p["loads"].pop();self.assertIsNone(run(p)["experimental_estimate"])
    def test_context_switch(self):
        p=fixture();p["loads"][-1]["context"]="different-calibration"
        self.assertIsNone(run(p)["experimental_estimate"])
    def test_outcome_context_switch(self):
        p=fixture()
        for o in p["outcomes"][-4:]:o["context"]="different-watch"
        self.assertIsNone(run(p)["experimental_estimate"])
    def test_unreviewed_outcome(self):
        p=fixture()
        for o in p["outcomes"]:o["comparable_reviewed"]=False
        self.assertEqual(run(p)["coverage"]["outcomes_usable"],0)
    def test_invalid_load_metric(self):
        p=fixture();p["load_metric"]="generic_tss_from_hr"
        with self.assertRaises(InputError):run(p)
    def test_invalid_outcome(self):
        p=fixture();p["outcomes"][0]["value"]=-1
        with self.assertRaises(InputError):run(p)
    def test_unclosed_day(self):
        p=fixture();p["loads"][-1]["date"]=str(DAY)
        with self.assertRaises(InputError):run(p)
    def test_future_availability(self):
        p=fixture();p["outcomes"][-1]["known_on"]=str(DAY+timedelta(days=1))
        with self.assertRaises(InputError):run(p)
    def test_delayed_load_no_lookahead(self):
        p=fixture();d=date.fromisoformat(p["loads"][50]["date"]);p["loads"][50]["known_on"]=str(d+timedelta(days=3))
        _,_,l,o=parse(p,1);self.assertIsNone(feature(d+timedelta(days=1),l,o,3))
        self.assertIsNotNone(feature(d+timedelta(days=3),l,o,3))
    def test_delayed_outcome_no_lookahead(self):
        p=fixture();d=date.fromisoformat(p["outcomes"][50]["date"]);p["outcomes"][50]["value"]=900;p["outcomes"][50]["known_on"]=str(d+timedelta(days=3))
        _,_,l,o=parse(p,1)
        x=feature(d+timedelta(days=1),l,o,3)
        self.assertNotEqual(x[0][-1],900)
    def test_same_day_outcome_excluded(self):
        p=fixture();_,_,l,o=parse(p,1);day=date.fromisoformat(p["outcomes"][50]["date"])
        actual=o[day][1];o[day]=(day,999);self.assertNotEqual(feature(day,l,o,3)[0][-1],999)
    def test_out_of_range(self):
        p=fixture();p["loads"][-1].update(status="complete",value=1440);r=run(p)
        self.assertIn("current_features_or_estimate_outside_training_range",r["reasons"])
    def test_deterministic(self):
        p=fixture();original=copy.deepcopy(p);self.assertEqual(run(p),run(p));self.assertEqual(p,original)
    def test_label_range(self):
        m=fit([(None,None,[i,1,1,1],i) for i in range(24)])
        self.assertIsNone(predict(m,[99,1,1,1]));self.assertIsNotNone(predict(m,[12,1,1,1]))
    def test_stale(self):
        p=fixture();p["outcomes"]=p["outcomes"][:-30];r=run(p);self.assertIn("validation_stale",r["reasons"])
    def test_no_context_mixing(self):
        p=fixture()
        for row in p["loads"]:row["context"]="other"
        self.assertEqual(run(p)["coverage"]["load_days_usable"],0)
