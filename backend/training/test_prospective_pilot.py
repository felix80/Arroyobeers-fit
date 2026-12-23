import os,tempfile,unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from cycling_engine.metrics import InputError
from cycling_prospective import ObservationArchive,PredictionLedger
from cycling_prospective import pilot
from zoneinfo import ZoneInfo
from training.test_prospective_archive import outcome

BASE=datetime(2027,1,1,9,tzinfo=timezone.utc)
GROUP=["duration_minutes","overnight_hrv_ms","load","watch-v1"]
def at(i,h=9):return BASE+timedelta(days=i,hours=h-9)
def day(i):return str(at(i).date())
def fake(i,model=50,version=pilot.POINT_VERSION):
    return {"forecast_version":version,"target_date":day(i),"status":"experimental_forecast" if model is not None else "insufficient_evidence",
            "model":model,"baselines":dict(persistence=60,recent_median=61,historical_median=62)}
def reg():return dict(kind="pilot_registration",key=GROUP,start=day(2),captured_at=at(0).isoformat(timespec="microseconds"),protocol=pilot.PROTOCOL)
def freeze(i,model=50,h=9,version=pilot.POINT_VERSION,interval=None):
    f=fake(i,model,version);f["interval"]=interval
    return dict(kind="freeze",key=[day(i)]+GROUP,captured_at=at(i-1,h).isoformat(timespec="microseconds"),forecast=f)
def score(i,error=1,when=None,base_error=10,covered=True):
    return dict(kind="score",key=[day(i)]+GROUP,captured_at=at(i+2 if when is None else when).isoformat(timespec="microseconds"),point_version=pilot.POINT_VERSION,
                errors=dict(model=error,persistence=base_error,recent_median=base_error+1,historical_median=base_error+2),signed_model_error=-error,interval_covered=covered)
def evaluate(rows,now=107):
    return pilot.evaluate(reg(),rows,at(now),ZoneInfo("Europe/Madrid"))

class EvaluationTests(unittest.TestCase):
    def test_calendar_missing(self):
        r=evaluate([],now=12)
        self.assertEqual(r["closed_target_days"],10);self.assertEqual(r["missing_registrations"],10)
        self.assertEqual(r["status"],"collecting_or_followup")
    def test_missing_and_late(self):
        r=evaluate([freeze(2,h=15),score(2),freeze(3),score(3,when=106),freeze(4,version="new"),score(4),freeze(5,None)],now=107)
        self.assertEqual(r["late_issues"],1);self.assertEqual(r["version_exclusions"],1)
        self.assertEqual(r["abstentions"],1);self.assertEqual(r["matched_days"],0);self.assertFalse(r["deployment_authorized"])
    def test_final_strong_model(self):
        rows=[]
        for i in range(2,92):
            rows.extend([freeze(i,interval={"lower":48,"upper":52}),score(i)])
        r=evaluate(rows);self.assertEqual(r["status"],"candidate_for_supervised_review")
        self.assertTrue(all(r["criteria"].values()));self.assertEqual(r["matched_days"],90)
        self.assertEqual(r["signed_error_mean"],-1);self.assertEqual(r["model_rmse"],1)
        self.assertFalse(r["physiological_validation"])
    def test_bad_model(self):
        rows=[e for i in range(2,92) for e in (freeze(i,interval={"lower":48,"upper":52}),score(i,error=20,covered=False))]
        r=evaluate(rows);self.assertEqual(r["status"],"criteria_not_met");self.assertFalse(r["criteria"]["beats_each_baseline"])
    def test_zero_baseline(self):
        rows=[e for i in range(2,92) for e in (freeze(i),score(i,error=0,base_error=0))]
        self.assertFalse(evaluate(rows)["criteria"]["beats_each_baseline"])
    def test_drift(self):
        rows=[(at(i).date(),{"model":1 if i<28 else 3}) for i in range(42)]
        self.assertEqual(pilot.drift(rows,at(41).date())["status"],"error_increase_review")
    def test_block_insufficient(self):
        self.assertIsNone(pilot.block_interval([(at(i).date(),1) for i in range(49)],BASE.date()))
    def test_interim_cannot_pass(self):
        rows=[e for i in range(2,92) for e in (freeze(i,interval={"lower":48,"upper":52}),score(i))]
        self.assertEqual(evaluate(rows,now=105)["status"],"collecting_or_followup")
    def test_interval_min_prior_and_future_excluded(self):
        rows=[e for i in range(2,32) for e in (freeze(i),score(i,when=i+2))]
        key=[day(35)]+GROUP;f=fake(35)
        self.assertIsNone(pilot.interval_for(rows,key,f,at(33))) # score at exact time excluded
        r=pilot.interval_for(rows,key,f,at(34))
        self.assertEqual(r["calibration_n"],30);self.assertEqual((r["lower"],r["upper"]),(49,51))
    def test_interval_context_version(self):
        rows=[e for i in range(2,32) for e in (freeze(i),score(i))]
        rows[0]["forecast"]["forecast_version"]="different"
        self.assertIsNone(pilot.interval_for(rows,[day(35)]+GROUP,fake(35),at(34)))
    def test_interval_window(self):
        rows=[e for i in range(2,32) for e in (freeze(i),score(i))]
        self.assertIsNone(pilot.interval_for(rows,[day(150)]+GROUP,fake(150),at(149)))
    def test_interval_not_guaranteed(self):
        rows=[e for i in range(2,32) for e in (freeze(i),score(i))]
        self.assertFalse(pilot.interval_for(rows,[day(35)]+GROUP,fake(35),at(34))["guaranteed_coverage"])

@unittest.skipUnless(os.name=="posix","POSIX")
class PilotLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.a=ObservationArchive(self.root/"archive",b"k"*32,1);self.l=PredictionLedger(self.a)
    def tearDown(self):
        self.a.close();self.tmp.cleanup()
    def register(self):
        with patch("cycling_prospective.archive.utc_now",return_value=at(0)):
            return self.l.register_pilot(1,*GROUP,consented=True,explicit_protocol_review=True)
    def test_registration_and_duplicate(self):
        self.assertEqual(self.register()["start"],day(2))
        with self.assertRaises(InputError):self.register()
    def test_review_and_owner(self):
        with self.assertRaises(InputError):self.l.register_pilot(1,*GROUP,consented=True)
        with self.assertRaises(InputError):self.l.register_pilot(2,*GROUP,consented=True,explicit_protocol_review=True)
    def test_pilot_report_private(self):
        self.register()
        with patch("cycling_prospective.archive.utc_now",return_value=at(5)):
            self.assertNotIn("watch-v1",str(self.l.pilot_report(1,consented=True)))
    def test_registration_anchor(self):
        receipt=self.register()["anchor"]
        with self.a.db:self.a.db.execute("DELETE FROM forecast_events")
        with self.assertRaises(InputError):self.l.verify_anchor(1,receipt,consented=True)
    def test_score_frozen_signed_error_and_interval(self):
        self.register()
        with patch("cycling_prospective.archive.utc_now",return_value=at(1)),patch("cycling_prospective.ledger.forecast",return_value=fake(2)),patch("cycling_prospective.pilot.interval_for",return_value={"lower":49,"upper":51}):
            self.l.freeze(1,*GROUP,consented=True,context_reviewed=True)
        with patch("cycling_prospective.archive.utc_now",return_value=at(3)):
            self.a.append(1,outcome(52,day(2)),consented=True)
        with patch("cycling_prospective.archive.utc_now",return_value=at(4)):
            self.l.score_due(1,consented=True);r=self.l.pilot_report(1,consented=True)["pilots"][0]
        self.assertEqual(r["signed_error_mean"],-2);self.assertEqual(r["intervals"]["empirical_coverage"],0)

class MonitoringTests(unittest.TestCase):
    def test_transient_error_change_remains_visible(self):
        rows=[e for i in range(2,92) for e in (freeze(i),score(i,error=1 if i<45 or i>=75 else 5))]
        r=evaluate(rows)
        self.assertGreater(r["historical_monitoring_counts"].get("error_increase_review",0),0)
        self.assertEqual(r["error_drift"]["status"],"no_error_increase_flag")
