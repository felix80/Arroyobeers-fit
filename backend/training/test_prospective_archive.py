import os,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from cycling_prospective.archive import ObservationArchive
from cycling_engine.metrics import InputError
def at(day,h=12):return datetime(2026,12,day,h,tzinfo=timezone.utc)
def load(value=60,day="2026-12-10",status="complete",review=True,context="duration-v1"):
    return {"kind":"load","metric":"duration_minutes","date":day,"context":context,"status":status,"value":value,"reviewed":review}
def outcome(value=55,day="2026-12-10",review=True):
    return {"kind":"outcome","metric":"overnight_hrv_ms","date":day,"context":"watch-v1","status":"observed","value":value,"reviewed":review}
@unittest.skipUnless(os.name=="posix","POSIX private storage")
class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)/"store";self.key=b"k"*32
        self.a=ObservationArchive(self.root,self.key,1)
    def tearDown(self):
        self.a.close();self.tmp.cleanup()
    def add(self,r,day=11):
        with patch("cycling_prospective.archive.utc_now",return_value=at(day)):
            return self.a.append(1,r,consented=True)
    def payload(self,day):
        with patch("cycling_prospective.archive.utc_now",return_value=at(20)):
            return self.a.learning_payload(1,f"2026-12-{day:02}", "duration_minutes","overnight_hrv_ms","duration-v1","watch-v1",consented=True,context_reviewed=True)
    def test_not_available_same_day(self):
        self.add(load());self.assertEqual(self.payload(11)["loads"],[])
        self.assertEqual(self.payload(12)["loads"][0]["known_on"],"2026-12-12")
    def test_backfill_not_backdated(self):
        self.add(load(),day=17);self.assertEqual(self.payload(15)["loads"],[])
        self.assertEqual(self.payload(18)["loads"][0]["known_on"],"2026-12-18")
    def test_revisions_asof(self):
        self.add(load(),11);self.add(load(75),14)
        self.assertEqual(self.payload(13)["loads"][0]["value"],60)
        self.assertEqual(self.payload(15)["loads"][0]["value"],75)
        self.assertEqual(self.payload(15)["loads"][0]["known_on"],"2026-12-15")
    def test_unknown_not_rest(self):
        self.add(load(None,status="unknown"))
        self.assertEqual(self.payload(12)["loads"][0]["status"],"unknown")
        self.assertIsNone(self.payload(12)["loads"][0]["value"])
    def test_unreviewed_not_usable(self):
        self.add(load(review=False));self.add(outcome(review=False))
        p=self.payload(12);self.assertIsNone(p["loads"][0]["value"]);self.assertEqual(p["outcomes"],[])
    def test_context_switch(self):
        self.add(load(),11);self.add(load(context="other-context"),14)
        self.assertEqual(self.payload(15)["loads"],[])
    def test_verified_rest(self):
        self.add(load(0,status="rest"));self.assertEqual(self.payload(12)["loads"][0]["value"],0)
    def test_outcome_available(self):
        self.add(outcome());self.assertEqual(self.payload(12)["outcomes"][0]["value"],55)
    def test_owner_consent(self):
        with self.assertRaises(InputError):self.a.append(2,load(),consented=True)
        with self.assertRaises(InputError):self.a.append(1,load())
    def test_open_day(self):
        with self.assertRaises(InputError):self.add(load(day="2026-12-11"))
    def test_clock_rollback(self):
        self.add(load(),14)
        with self.assertRaises(InputError):self.add(load(),13)
    def test_encrypted_value(self):
        self.add(load(context="private_sensitive_context"))
        self.assertNotIn(b"private_sensitive_context",(self.root/"prospective.sqlite3").read_bytes())
    def test_wrong_owner_key_zone(self):
        for key,uid,zone in ((b"x"*32,1,"Europe/Madrid"),(self.key,2,"Europe/Madrid"),(self.key,1,"UTC")):
            with self.assertRaises(InputError):ObservationArchive(self.root,key,uid,zone)
    def test_chain_damage(self):
        self.add(load());self.add(outcome())
        with self.a.db:self.a.db.execute("UPDATE events SET data=? WHERE seq=1",(b"x",))
        with self.assertRaises(InputError):self.payload(12)
    def test_chain_gap(self):
        self.add(load());self.add(outcome())
        with self.a.db:self.a.db.execute("DELETE FROM events WHERE seq=1")
        with self.assertRaises(InputError):self.payload(12)
    def test_erasure_permission(self):
        self.add(load())
        with self.assertRaises(InputError):self.a.erase(1)
        self.assertEqual(self.a.erase(1,authorized=True),1)
        self.assertEqual(self.payload(12)["loads"],[])
    def test_learning_no_decision(self):
        self.add(load());self.add(outcome())
        with patch("cycling_prospective.archive.utc_now",return_value=at(20)):
            r=self.a.evaluate(1,"2026-12-12","duration_minutes","overnight_hrv_ms","duration-v1","watch-v1",consented=True,context_reviewed=True)
        self.assertEqual(r["status"],"insufficient_evidence");self.assertFalse(r["automatic_training_decision"])
    def test_future_asof(self):
        with patch("cycling_prospective.archive.utc_now",return_value=at(12)):
            with self.assertRaises(InputError):self.a.learning_payload(1,"2026-12-13","duration_minutes","overnight_hrv_ms","duration-v1","watch-v1",consented=True)
if __name__=="__main__":unittest.main()
