import os,tempfile,unittest
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch
from cycling_prospective.archive import ObservationArchive
from cycling_prospective.ledger import PredictionLedger
from cycling_prospective.forecast import origin_features,forecast
from cycling_engine.metrics import InputError
from training.test_prospective_archive import at,load,outcome

class ForecastTests(unittest.TestCase):
    def test_calendar_cutoff(self):
        target=date(2026,12,20); origin=target-timedelta(days=1)
        loads={target-timedelta(days=k):(target-timedelta(days=k-2),float(k)) for k in range(3,31)}
        outcomes={target-timedelta(days=3):(origin,50),target-timedelta(days=2):(target,100)}
        x,b=origin_features(target,loads,outcomes,3)
        self.assertEqual(x,[3,6.5,20,50]);self.assertEqual(b["persistence"],50)
        loads[target-timedelta(days=3)]=(target,3)
        self.assertIsNone(origin_features(target,loads,outcomes,3)[0])
    def test_no_recent_outcome(self):
        t=date(2026,12,20)
        self.assertEqual(origin_features(t,{}, {t-timedelta(days=8):(t-timedelta(days=6),50)},3),(None,None))
    def test_real_model_synthetic_history(self):
        t=date(2026,12,20);start=t-timedelta(days=100)
        vals=[40+(i*37)%85 for i in range(100)]
        l=[];o=[]
        for i in range(99):
            d=start+timedelta(days=i);k=d+timedelta(days=2)
            if k>t:continue
            l.append(dict(date=str(d),known_on=str(k),status="complete",value=vals[i],context="L"))
            if i>=3:o.append(dict(date=str(d),known_on=str(k),value=30+vals[i-3]*.4,context="O",comparable_reviewed=True))
        p=dict(owner_id=1,as_of=str(t),load_metric="duration_minutes",outcome_metric="overnight_hrv_ms",load_context="L",outcome_context="O",origin="timestamped_archive",context_reviewed=True,availability_reviewed=True,loads=l,outcomes=o)
        r=forecast(p,1)
        self.assertGreaterEqual(r["validation_scored"],12);self.assertEqual(r["target_date"],"2026-12-21")
        self.assertEqual(r["status"],"experimental_forecast");self.assertIsNotNone(r["model"])
        p["context_reviewed"]=False;self.assertIsNone(forecast(p,1)["model"])
        p["origin"]="historical_reconstructed"
        with self.assertRaises(InputError):forecast(p,1)
@unittest.skipUnless(os.name=="posix","POSIX private storage")
class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.a=ObservationArchive(Path(self.tmp.name)/"db",b"k"*32,1)
        self.l=PredictionLedger(self.a)
    def tearDown(self):
        self.a.close();self.tmp.cleanup()
    def freeze(self,day=11,review=True,context="watch-v1",mock=False,**kw):
        with patch("cycling_prospective.archive.utc_now",return_value=at(day)):
            args=(1,"duration_minutes","overnight_hrv_ms","duration-v1",context)
            if not mock:return self.l.freeze(*args,consented=True,context_reviewed=review,**kw)
            f=dict(target_date=str(at(day+1).date()),status="experimental_forecast",model=50,baselines=dict(persistence=55,recent_median=58,historical_median=60))
            with patch("cycling_prospective.ledger.forecast",return_value=f):
                return self.l.freeze(*args,consented=True,context_reviewed=review,**kw)
    def add(self,r,day):
        with patch("cycling_prospective.archive.utc_now",return_value=at(day)):
            self.a.append(1,r,consented=True)
    def score(self,day):
        with patch("cycling_prospective.archive.utc_now",return_value=at(day)):
            return self.l.score_due(1,consented=True)
    def report(self):return self.l.report(1,consented=True)
    def test_single_freeze(self):
        r=self.freeze();self.assertTrue(r["frozen"])
        with self.assertRaises(InputError):self.freeze()
        self.assertEqual(self.report()["groups"][0]["registered_origins"],1)
    def test_scores_after_availability_and_once(self):
        self.freeze(mock=True);self.add(outcome(52,"2026-12-12"),13)
        self.assertEqual(self.score(13)["new_scores"],0)
        self.assertEqual(self.score(14)["new_scores"],1)
        self.add(outcome(60,"2026-12-12"),15)
        self.assertEqual(self.score(16)["new_scores"],0)
        g=self.report()["groups"][0]
        self.assertEqual(g["matched_mae"],dict(model=2,persistence=3,recent_median=6,historical_median=8))
    def test_unreviewed_outcome(self):
        self.freeze(mock=True);self.add(outcome(52,"2026-12-12",False),13)
        self.assertEqual(self.score(14)["new_scores"],0)
    def test_abstention_counted(self):
        self.freeze(review=False);self.add(outcome(52,"2026-12-12"),13)
        self.score(14);g=self.report()["groups"][0]
        self.assertEqual(g["outcomes_scored"],1);self.assertEqual(g["model_issued"],0);self.assertIsNone(g["matched_mae"])
    def test_anchor_prefix_and_truncation(self):
        r=self.freeze()["anchor"];self.freeze(day=12,expected_anchor=r)
        self.assertTrue(self.l.verify_anchor(1,r,consented=True))
        with self.a.db:self.a.db.execute("DELETE FROM forecast_events")
        with self.assertRaises(InputError):self.l.verify_anchor(1,r,consented=True)
    def test_observation_anchor_truncation(self):
        self.add(load(),10+1);r=self.l.anchor(1,consented=True)
        with self.a.db:self.a.db.execute("DELETE FROM events")
        with self.assertRaises(InputError):self.l.verify_anchor(1,r,consented=True)
    def test_clock_rollback(self):
        self.freeze(day=12)
        with self.assertRaises(InputError):self.freeze(day=11)
    def test_erase(self):
        self.freeze()
        self.a.erase(1,authorized=True)
        self.assertEqual(self.report()["groups"],[])
    def test_owner_consent(self):
        with self.assertRaises(InputError):self.l.report(2,consented=True)
        with self.assertRaises(InputError):self.l.report(1)
    def test_context_separate_private(self):
        for c in ("private_context_a","private_context_b"):self.freeze(context=c)
        self.assertEqual(len(self.report()["groups"]),2)
        self.assertNotIn("private_context",str(self.report()))
        self.assertNotIn(b"private_context",(Path(self.tmp.name)/"db"/"prospective.sqlite3").read_bytes())
