"""Encrypted freeze-and-score ledger, tied to the observation archive and owner."""
import os,json,hashlib,hmac
from collections import Counter
from datetime import timedelta
from math import fsum
from cycling_engine.metrics import InputError,iso_date
from garmin_ingest.store import canonical,owner
from . import archive as av
from .forecast import forecast
from . import pilot
VERSION="0.27.0"
BASES=("persistence","recent_median","historical_median")
MAX_EVENTS=20000
class PredictionLedger:
    def __init__(self,archive):
        if not isinstance(archive,av.ObservationArchive):raise InputError("owner archive required")
        self.archive=archive;self.db=archive.db
        with self.db:self.db.execute("CREATE TABLE IF NOT EXISTS forecast_events (seq INTEGER PRIMARY KEY,nonce BLOB NOT NULL,data BLOB NOT NULL)")
    def _aad(self,seq,prev):return canonical(["forecast-v1",self.archive.uid,self.archive.zone_name,seq,prev.hex()])
    def _scan(self):
        rows=self.db.execute("SELECT seq,nonce,data FROM forecast_events ORDER BY seq LIMIT ?",(MAX_EVENTS+1,)).fetchall()
        if len(rows)>MAX_EVENTS:raise InputError("forecast limit")
        prev=av.ZERO;out=[];last=None
        for seq,(idx,n,p) in enumerate(rows,1):
            if seq!=idx:raise InputError("forecast sequence gap")
            try:
                e=json.loads(self.archive.aead.decrypt(n,p,self._aad(seq,prev)));dt=av.parse_stamp(e["captured_at"])
                if last is not None and dt<last:raise InputError("forecast clock rollback")
                if e["kind"] not in ("freeze","score","pilot_registration"):raise InputError("invalid forecast event")
            except Exception:raise InputError("damaged forecast archive") from None
            out.append(e);last=dt;prev=hashlib.sha256(n+p).digest()
        return out,prev
    def _append(self,rows,prev,e):
        if len(rows)>=MAX_EVENTS:raise InputError("forecast limit")
        if rows and av.parse_stamp(e["captured_at"])<av.parse_stamp(rows[-1]["captured_at"]):raise InputError("forecast clock rollback")
        seq=len(rows)+1;nonce=os.urandom(12)
        data=self.archive.aead.encrypt(nonce,canonical(e),self._aad(seq,prev))
        self.db.execute("INSERT INTO forecast_events VALUES(?,?,?)",(seq,nonce,data))
        return hashlib.sha256(nonce+data).digest()
    def _check_observation_clock(self,now):
        rows,_=self.archive.scan()
        if rows and rows[-1][0]>now:raise InputError("observation clock rollback")
    def _heads(self):
        obs,oh=self.archive.scan();pred,ph=self._scan()
        return {"observation":{"sequence":len(obs),"digest":oh.hex()},"forecast":{"sequence":len(pred),"digest":ph.hex()}}
    def anchor(self,uid,*,consented=False):
        self.archive.authorize(uid,consented)
        # Receipt must be independently retained by trusted backend, not alongside DB only.
        return self._heads()
    def verify_anchor(self,uid,anchor,*,consented=False):
        self.archive.authorize(uid,consented);heads=self._heads()
        if not isinstance(anchor,dict) or set(anchor)!=set(heads):raise InputError("invalid anchor")
        for k,table in (("observation","events"),("forecast","forecast_events")):
            r=anchor[k]
            if not isinstance(r,dict) or set(r)!={"sequence","digest"} or type(r["sequence"]) is not int or not isinstance(r["digest"],str) or not 0<=r["sequence"]<=heads[k]["sequence"]:raise InputError("anchor rollback or malformed")
            seq=r["sequence"]
            if seq==0:actual=av.ZERO.hex()
            else:
                q=self.db.execute("SELECT nonce,data FROM "+table+" WHERE seq=?",(seq,)).fetchone()
                if not q:raise InputError("anchor missing")
                actual=hashlib.sha256(q[0]+q[1]).hexdigest()
            if not hmac.compare_digest(actual,r["digest"]):raise InputError("anchor mismatch")
        return True
    def freeze(self,uid,load_metric,outcome_metric,load_context,outcome_context,*,consented=False,context_reviewed=False,expected_anchor=None):
        self.archive.authorize(uid,consented)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if expected_anchor is not None:self.verify_anchor(uid,expected_anchor,consented=True)
            now=av.utc_now();self._check_observation_clock(now);issue=now.astimezone(self.archive.zone).date();target=str(issue+timedelta(days=1))
            rows,prev=self._scan();key=[target,load_metric,outcome_metric,load_context,outcome_context]
            if any(e["kind"]=="freeze" and e["key"]==key for e in rows):raise InputError("forecast already frozen")
            p=self.archive.learning_payload(uid,str(issue),load_metric,outcome_metric,load_context,outcome_context,consented=True,context_reviewed=context_reviewed)
            f=forecast(p,uid)
            if f["target_date"]!=target:raise InputError("forecast date mismatch")
            # Refuse a computation crossing midnight; no request-supplied timestamp.
            closed=av.utc_now()
            if closed<now or closed.astimezone(self.archive.zone).date()!=issue:raise InputError("clock or issue day changed")
            f["interval"]=pilot.interval_for(rows,key,f,closed)
            e={"kind":"freeze","key":key,"captured_at":av.stamp(closed),"forecast":f,"observations_head":self._heads()["observation"]}
            self._append(rows,prev,e);receipt=self._heads();self.db.commit()
            return {"frozen":True,"model_status":f["status"],"anchor":receipt,"automatic_training_decision":False}
        except Exception:self.db.rollback();raise
    def score_due(self,uid,*,consented=False,expected_anchor=None):
        self.archive.authorize(uid,consented)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if expected_anchor is not None:self.verify_anchor(uid,expected_anchor,consented=True)
            now=av.utc_now();self._check_observation_clock(now);today=now.astimezone(self.archive.zone).date();rows,prev=self._scan()
            scored={tuple(e["key"]) for e in rows if e["kind"]=="score"};n=0
            for frozen in list(rows):
                if frozen["kind"]!="freeze":continue
                key=frozen["key"];target,lm,om,lc,oc=key
                if tuple(key) in scored or iso_date(target,"target")>=today:continue
                p=self.archive.learning_payload(uid,str(today),lm,om,lc,oc,consented=True,context_reviewed=True)
                observed=next((v for v in p["outcomes"] if v["date"]==target),None)
                if observed is None:continue
                f=frozen["forecast"];y=observed["value"];b=f["baselines"]
                errors={k:abs(b[k]-y) for k in BASES} if b is not None else {}
                if f["model"] is not None:errors["model"]=abs(f["model"]-y)
                e={"kind":"score","key":key,"captured_at":av.stamp(now),"outcome_known_on":observed["known_on"],
                   "errors":errors,"observations_head":self._heads()["observation"]}
                if f.get("forecast_version")==pilot.POINT_VERSION:
                    e["point_version"]=pilot.POINT_VERSION
                    if f["model"] is not None:e["signed_model_error"]=f["model"]-y
                    interval=f.get("interval")
                    if interval is not None:e["interval_covered"]=interval["lower"]<=y<=interval["upper"]
                prev=self._append(rows,prev,e);rows.append(e);n+=1
            receipt=self._heads();self.db.commit()
            return {"new_scores":n,"anchor":receipt,"automatic_training_decision":False}
        except Exception:self.db.rollback();raise
    def register_pilot(self,uid,load_metric,outcome_metric,load_context,outcome_context,*,consented=False,explicit_protocol_review=False):
        self.archive.authorize(uid,consented)
        if explicit_protocol_review is not True:raise InputError("explicit pilot protocol review required")
        key=pilot.group_key(load_metric,outcome_metric,load_context,outcome_context)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            now=av.utc_now();self._check_observation_clock(now);rows,prev=self._scan()
            if any(e["kind"]=="pilot_registration" and e["key"]==key for e in rows):raise InputError("pilot already registered")
            start=now.astimezone(self.archive.zone).date()+timedelta(days=2)
            e={"kind":"pilot_registration","key":key,"captured_at":av.stamp(now),"start":str(start),"protocol":pilot.PROTOCOL}
            self._append(rows,prev,e);receipt=self._heads();self.db.commit()
            return {"registered":True,"start":str(start),"protocol":pilot.PROTOCOL,"anchor":receipt,"automatic_training_decision":False}
        except Exception:self.db.rollback();raise
    def pilot_report(self,uid,*,consented=False):
        self.archive.authorize(uid,consented);rows,_=self._scan();now=av.utc_now()
        self._check_observation_clock(now)
        if rows and av.parse_stamp(rows[-1]["captured_at"])>now:raise InputError("forecast clock rollback")
        regs=[e for e in rows if e["kind"]=="pilot_registration"]
        if any(e["protocol"]!=pilot.PROTOCOL for e in regs):raise InputError("unsupported pilot protocol")
        return {"version":VERSION,"pilots":[pilot.evaluate(e,rows,now,self.archive.zone) for e in regs],
                "physiological_validation":False,"automatic_training_decision":False,"deployment_authorized":False}
    def report(self,uid,*,consented=False):
        self.archive.authorize(uid,consented);rows,_=self._scan()
        frozen={tuple(e["key"]):e["forecast"] for e in rows if e["kind"]=="freeze"}
        scored={tuple(e["key"]):e["errors"] for e in rows if e["kind"]=="score"}
        groups={}
        # Separate metrics and contexts; do not aggregate errors in different units.
        for key,f in frozen.items():
            group=key[1:]
            g=groups.setdefault(group,{"eligible":0,"observed":0,"issued":0,"scored_model":0,"matched":[],"baseline_only":[],"statuses":Counter()})
            g["eligible"]+=1;g["statuses"][f["status"]]+=1;g["issued"]+=f["model"] is not None
            if key not in scored:continue
            g["observed"]+=1;err=scored[key]
            if all(k in err for k in BASES):g["baseline_only"].append(err)
            if "model" in err and all(k in err for k in BASES):g["matched"].append(err);g["scored_model"]+=1
        out=[]
        for i,(group,g) in enumerate(sorted(groups.items()),1):
            m=g["matched"];b=g["baseline_only"]
            out.append({"group":i,"load_metric":group[0],"outcome_metric":group[1],"registered_origins":g["eligible"],
                        "outcomes_scored":g["observed"],"missing_or_pending":g["eligible"]-g["observed"],
                        "model_issued":g["issued"],"model_scored_on_matched_origins":g["scored_model"],"statuses":dict(g["statuses"]),
                        "matched_mae":{k:round(fsum(v[k] for v in m)/len(m),4) for k in ("model",)+BASES} if m else None,
                        "all_baseline_origins":len(b),"all_baseline_mae":{k:round(fsum(v[k] for v in b)/len(b),4) for k in BASES} if b else None})
        return {"version":VERSION,"groups":out,"no_context_labels_exported":True,"physiological_validation":False,
                "automatic_training_decision":False,"not_a_prescription":True}
