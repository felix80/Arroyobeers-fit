"""Disposable end-to-end trial of the genuine archive, model and scoring ledger."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from secrets import token_bytes
from unittest.mock import patch
from cycling_engine import InputError
from cycling_prospective import ObservationArchive,PredictionLedger

BASE=datetime(2027,1,1,8,tzinfo=timezone.utc)
GROUP=("duration_minutes","overnight_hrv_ms","synthetic-duration","synthetic-watch")
def at(i):return BASE+timedelta(days=i)
def date(i):return str(at(i).date())
def load(i):return 40+(i*37)%85
def observations(i):
    return [{"kind":"load","metric":GROUP[0],"date":date(i),"context":GROUP[2],"status":"complete","value":load(i),"reviewed":True},
            {"kind":"outcome","metric":GROUP[1],"date":date(i),"context":GROUP[3],"status":"observed","value":30+.4*load(i-3),"reviewed":True}]

def blocked(fn):
    try:fn()
    except InputError:return True
    return False

def run_trial():
    key=token_bytes(32)
    with TemporaryDirectory(prefix="arroyobeers-learning-trial-") as tmp:
        root=Path(tmp)/"archive"
        with ObservationArchive(root,key,1) as a:
            l=PredictionLedger(a)
            consent_blocked=blocked(lambda:a.append_batch(1,observations(-1)))
            foreign_blocked=blocked(lambda:a.append_batch(2,observations(-1),consented=True))
            for i in range(-100,2):
                with patch("cycling_prospective.archive.utc_now",return_value=at(i)):
                    a.append_batch(1,observations(i-1),consented=True)
                    if i==0:reg=l.register_pilot(1,*GROUP,consented=True,explicit_protocol_review=True)
                    if i==1:
                        f=l.freeze(1,*GROUP,consented=True,context_reviewed=True)
                        duplicate=blocked(lambda:l.freeze(1,*GROUP,consented=True,context_reviewed=True))
                        same_day=a.learning_payload(1,date(1),*GROUP,consented=True,context_reviewed=True)
                        capture_not_yet_available=not any(r["date"]==date(0) for r in same_day["outcomes"])
            anchor=f["anchor"]
            encrypted=b"synthetic-watch" not in (root/"prospective.sqlite3").read_bytes()
        with ObservationArchive(root,key,1) as a:
            l=PredictionLedger(a)
            reopened=l.anchor(1,consented=True)==anchor
            l.verify_anchor(1,anchor,consented=True)
            with patch("cycling_prospective.archive.utc_now",return_value=at(3)):
                a.append_batch(1,observations(2),consented=True)
                too_early=l.score_due(1,consented=True)["new_scores"]==0
            with patch("cycling_prospective.archive.utc_now",return_value=at(4)):
                scored=l.score_due(1,consented=True)["new_scores"]==1
                repeated=l.score_due(1,consented=True)["new_scores"]==0
                report=l.pilot_report(1,consented=True)
            head=l.anchor(1,consented=True)
            with a.db:a.db.execute("DELETE FROM forecast_events WHERE seq=(SELECT max(seq) FROM forecast_events)")
            rollback_blocked=blocked(lambda:l.verify_anchor(1,head,consented=True))
            # The anchor is retained separately in memory in this trial;
            # it is not evidence of production backup/rollback protection.
            a.erase(1,authorized=True)
            erased=l.anchor(1,consented=True)["observation"]["sequence"]==0 and l.anchor(1,consented=True)["forecast"]["sequence"]==0
        result={"synthetic_only":True,"separate_consent_argument_required":consent_blocked,
                "foreign_owner_blocked":foreign_blocked,"ciphertext_no_context_plaintext":encrypted,
                "archive_reopened_with_same_head":reopened,"same_day_capture_not_available":capture_not_yet_available,
                "pilot_registered":reg["registered"],"genuine_model_forecast_status":f["model_status"],
                "duplicate_forecast_blocked":duplicate,"score_before_availability_blocked":too_early,
                "forecast_scored_once":scored and repeated,"tail_rollback_detected_with_saved_anchor":rollback_blocked,
                "authorized_erase":erased,"pilot_not_finished":report["pilots"][0]["status"]=="collecting_or_followup",
                "actual_account_consent_modified":False,"real_model_fit":False,
                "physiological_validation":False,"automatic_training_decision":False}
    result["isolated_directory_removed"]=not Path(tmp).exists()
    required=[k for k in result if k not in ("genuine_model_forecast_status","actual_account_consent_modified","real_model_fit","physiological_validation","automatic_training_decision")]
    if not all(result[k] for k in required) or f["model_status"]!="experimental_forecast":
        raise ValueError("prospective trial invariant failed")
    return result
