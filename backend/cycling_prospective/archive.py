"""Encrypted chronological evidence ledger for trusted backend use, no backdating."""
import os,stat,sqlite3,json,hashlib
from pathlib import Path
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cycling_engine.metrics import InputError,number,iso_date
from garmin_ingest.store import owner,canonical
from cycling_learning.model import LOADS,OUTCOMES,ident,evaluate_individual

VERSION="0.24.0"
MAX_EVENTS=10000
ZERO=b"\0"*32
def utc_now():return datetime.now(timezone.utc)
def stamp(dt):
    if not isinstance(dt,datetime) or dt.tzinfo is None:raise InputError("trusted UTC timestamp required")
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
def parse_stamp(v):
    try:d=datetime.fromisoformat(v)
    except (TypeError,ValueError):raise InputError("invalid archive timestamp") from None
    if stamp(d)!=v:raise InputError("noncanonical timestamp")
    return d

def normalize(raw):
    keys={"kind","metric","date","context","status","value","reviewed"}
    if not isinstance(raw,dict) or set(raw)!=keys:raise InputError("invalid observation fields")
    kind=raw["kind"];metric=raw["metric"]
    if kind not in ("load","outcome") or metric not in (LOADS if kind=="load" else OUTCOMES):raise InputError("invalid observation metric")
    d=str(iso_date(raw["date"],"date"));context=ident(raw["context"]);reviewed=raw["reviewed"]
    if type(reviewed) is not bool:raise InputError("review flag required")
    status=raw["status"];v=raw["value"]
    allowed=("complete","rest","unknown") if kind=="load" else ("observed","unknown")
    if status not in allowed:raise InputError("invalid observation status")
    if status=="unknown":
        if v is not None:raise InputError("unknown value must be null")
    elif kind=="load":
        v=number(v,"load",maximum=LOADS[metric])
        if status=="rest" and v!=0 or status=="complete" and metric=="duration_minutes" and not v:raise InputError("load contradiction")
    else:v=number(v,"outcome",minimum=OUTCOMES[metric][0],maximum=OUTCOMES[metric][1])
    return {"kind":kind,"metric":metric,"date":d,"context":context,"status":status,"value":v,"reviewed":reviewed}

class ObservationArchive:
    """One owner, dedicated external key and fixed timezone. Trusted server only.
    Chain detects edits/reordering and interior deletion, not rollback of the entire archive or tail.
    """
    def __init__(self,root,key,uid,zone="Europe/Madrid"):
        self.uid=owner(uid);self.zone=ZoneInfo(zone);self.zone_name=self.zone.key
        if not isinstance(key,bytes) or len(key)!=32:raise InputError("dedicated 32-byte archive key required")
        if os.name!="posix":raise InputError("private POSIX storage required; Windows ACL integration pending")
        self.aead=AESGCM(key)
        root=Path(root);root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if root.is_symlink() or not root.is_dir() or stat.S_IMODE(root.stat().st_mode)&0o077:raise InputError("private archive directory required")
        path=root/"prospective.sqlite3"
        if path.is_symlink() or (path.exists() and not path.is_file()):raise InputError("invalid archive path")
        fd=os.open(path,os.O_CREAT|os.O_RDWR|getattr(os,"O_NOFOLLOW",0),0o600)
        try:
            if stat.S_IMODE(os.fstat(fd).st_mode)&0o077:raise InputError("private archive database required")
        finally:os.close(fd)
        self.db=sqlite3.connect(path,timeout=10)
        try:
            self.db.execute("PRAGMA journal_mode=DELETE")
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.execute("CREATE TABLE IF NOT EXISTS keycheck (id INTEGER PRIMARY KEY CHECK(id=1),nonce BLOB NOT NULL,data BLOB NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY,nonce BLOB NOT NULL,data BLOB NOT NULL)")
            self.db.commit()
            self.db.execute("BEGIN IMMEDIATE")
            row=self.db.execute("SELECT nonce,data FROM keycheck WHERE id=1").fetchone()
            aad=canonical(["prospective-v1",self.uid,self.zone_name,"keycheck"])
            if row is None:
                nonce=os.urandom(12)
                self.db.execute("INSERT INTO keycheck VALUES(1,?,?)",(nonce,self.aead.encrypt(nonce,b"prospective-v1",aad)))
            else:
                try:valid=self.aead.decrypt(row[0],row[1],aad)==b"prospective-v1"
                except Exception:raise InputError("wrong owner/key/timezone or damaged archive") from None
                if not valid:raise InputError("invalid archive keycheck")
            self.db.commit()
        except Exception:self.db.close();raise
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):self.db.close()
    def authorize(self,uid,consented):
        if owner(uid)!=self.uid or consented is not True:raise InputError("owner and specific archive consent required")
    def aad(self,seq,previous):return canonical(["prospective-v1",self.uid,self.zone_name,seq,previous.hex()])
    def scan(self):
        rows=self.db.execute("SELECT seq,nonce,data FROM events ORDER BY seq LIMIT ?",(MAX_EVENTS+1,)).fetchall()
        if len(rows)>MAX_EVENTS:raise InputError("archive limit")
        prev=ZERO;out=[];last=None
        for expected,(seq,n,p) in enumerate(rows,1):
            if seq!=expected:raise InputError("archive sequence gap")
            try:
                event=json.loads(self.aead.decrypt(n,p,self.aad(seq,prev)))
                if set(event)!={"captured_at","observation"}:raise InputError("invalid event")
                dt=parse_stamp(event["captured_at"])
                if last is not None and dt<last:raise InputError("archive clock rollback")
                obs=normalize(event["observation"])
                if iso_date(obs["date"],"date")>=dt.astimezone(self.zone).date():raise InputError("observation was not closed at capture")
            except Exception:raise InputError("archive event damaged or invalid") from None
            out.append((dt,obs));last=dt;prev=hashlib.sha256(n+p).digest()
        return out,prev
    def append(self,uid,observation,*,consented=False):
        result=self.append_batch(uid,[observation],consented=consented,deduplicate=False)
        return {"sequence":result["sequence"],"capture_recorded":True,"private_value_exported":False}
    def append_batch(self,uid,observations,*,consented=False,deduplicate=True):
        self.authorize(uid,consented)
        if not isinstance(observations,list) or not 1<=len(observations)<=1500 or type(deduplicate) is not bool:
            raise InputError("invalid batch")
        obs=[normalize(row) for row in observations]
        self.db.execute("BEGIN IMMEDIATE")
        try:
            rows,prev=self.scan();now=utc_now();local=now.astimezone(self.zone).date()
            if any(iso_date(r["date"],"date")>=local for r in obs):raise InputError("only closed days")
            if rows and now<rows[-1][0]:raise InputError("clock rollback")
            latest={(r["kind"],r["metric"],r["date"]):r for _,r in rows}
            seq=len(rows);added=0
            for r in obs:
                k=(r["kind"],r["metric"],r["date"])
                if deduplicate and latest.get(k)==r:continue
                if seq>=MAX_EVENTS:raise InputError("archive limit")
                seq+=1;nonce=os.urandom(12)
                data=self.aead.encrypt(nonce,canonical({"captured_at":stamp(now),"observation":r}),self.aad(seq,prev))
                self.db.execute("INSERT INTO events VALUES(?,?,?)",(seq,nonce,data))
                prev=hashlib.sha256(nonce+data).digest();latest[k]=r;added+=1
            self.db.commit()
            return {"sequence":seq,"added":added,"unchanged":len(obs)-added,"private_value_exported":False}
        except Exception:self.db.rollback();raise
    def learning_payload(self,uid,as_of,load_metric,outcome_metric,load_context,outcome_context,*,consented=False,context_reviewed=False):
        """Conservative day-level availability: first usable day is next local day after capture.
        Latest eligible revision only; later corrections are not retroactively made available.
        """
        self.authorize(uid,consented);day=iso_date(as_of,"as_of")
        if day>utc_now().astimezone(self.zone).date():raise InputError("future evaluation date")
        if load_metric not in LOADS or outcome_metric not in OUTCOMES:raise InputError("unsupported metric")
        ident(load_context);ident(outcome_context)
        if type(context_reviewed) is not bool:raise InputError("context review flag required")
        rows,_=self.scan();latest={};first=day-timedelta(days=365)
        for dt,obs in rows:
            d=iso_date(obs["date"],"date");known=dt.astimezone(self.zone).date()+timedelta(days=1)
            if not first<=d<day or known>day:continue
            if (obs["kind"],obs["metric"]) not in (("load",load_metric),("outcome",outcome_metric)):continue
            latest[(obs["kind"],d)]=(known,obs)
        loads=[];outcomes=[]
        for (kind,d),(known,o) in sorted(latest.items()):
            if o["context"]!=(load_context if kind=="load" else outcome_context):continue
            common={"date":str(d),"known_on":str(known),"context":o["context"]}
            if kind=="load":
                ok=o["reviewed"] and o["status"]!="unknown"
                loads.append(dict(common,status=o["status"] if ok else "unknown",value=o["value"] if ok else None))
            elif o["reviewed"] and o["status"]=="observed":
                outcomes.append(dict(common,value=o["value"],comparable_reviewed=True))
        return {"owner_id":self.uid,"as_of":as_of,"load_metric":load_metric,"outcome_metric":outcome_metric,
                "load_context":load_context,"outcome_context":outcome_context,"origin":"timestamped_archive",
                "context_reviewed":context_reviewed,"availability_reviewed":True,"loads":loads,"outcomes":outcomes}
    def evaluate(self,uid,as_of,load_metric,outcome_metric,load_context,outcome_context,*,consented=False,context_reviewed=False):
        p=self.learning_payload(uid,as_of,load_metric,outcome_metric,load_context,outcome_context,consented=consented,context_reviewed=context_reviewed)
        return evaluate_individual(p,uid,training_owner_id=uid,consented=consented)
    def erase(self,uid,*,authorized=False):
        if owner(uid)!=self.uid or authorized is not True:raise InputError("explicit owner deletion authorization required")
        with self.db:
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='forecast_events'").fetchone():
                self.db.execute("DELETE FROM forecast_events")
            return self.db.execute("DELETE FROM events").rowcount
