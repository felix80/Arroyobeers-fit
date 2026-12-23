"""Private local SQLite + authenticated encryption, no keys stored."""
import os,sqlite3,json,gzip,base64,hashlib,stat,io
from pathlib import Path
from cycling_engine.metrics import InputError
MAX_PLAIN=100*1024*1024
def owner(v):
    if type(v) is not int or not 1<=v<=2**53-1:raise InputError("invalid owner")
    return v
def ident(v):
    if not isinstance(v,str) or not v.strip() or len(v)>150:raise InputError("invalid activity id")
    return v
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
class Store:
    def __init__(self,root,key):
        if not isinstance(key,bytes) or len(key)!=32:raise InputError("external AES-256 key required")
        try:from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as e:raise InputError("cryptography dependency required; no plaintext fallback") from e
        self.aead=AESGCM(key)
        root=Path(root)
        root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if root.is_symlink() or not root.is_dir() or stat.S_IMODE(root.stat().st_mode)&0o077:raise InputError("private 0700 storage directory required")
        path=root/"series.sqlite3"
        if path.is_symlink() or (path.exists() and not path.is_file()):raise InputError("invalid store path")
        fd=os.open(path,os.O_CREAT|os.O_RDWR|getattr(os,"O_NOFOLLOW",0),0o600)
        try:
            if stat.S_IMODE(os.fstat(fd).st_mode)&0o077:raise InputError("private 0600 database required")
        finally:os.close(fd)
        self.db=sqlite3.connect(path,timeout=10)
        try:
            self.db.execute("PRAGMA journal_mode=DELETE")
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.execute("CREATE TABLE IF NOT EXISTS keycheck (id INTEGER PRIMARY KEY CHECK(id=1), nonce BLOB NOT NULL, payload BLOB NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS activities (owner INTEGER NOT NULL, activity TEXT NOT NULL, sha TEXT NOT NULL, nonce BLOB NOT NULL, payload BLOB NOT NULL, PRIMARY KEY(owner,activity))")
            self.db.commit()
            self.db.execute("BEGIN IMMEDIATE")
            row=self.db.execute("SELECT nonce,payload FROM keycheck WHERE id=1").fetchone()
            if row is None:
                nonce=os.urandom(12);encrypted=self.aead.encrypt(nonce,b"garmin-ingest-v1",b"keycheck")
                self.db.execute("INSERT INTO keycheck VALUES(1,?,?)",(nonce,encrypted))
            else:
                try:valid=self.aead.decrypt(row[0],row[1],b"keycheck")==b"garmin-ingest-v1"
                except Exception:raise InputError("incorrect key or damaged store") from None
                if not valid:raise InputError("incorrect key or damaged store")
            self.db.commit()
        except Exception:
            self.db.close();raise
    def close(self):self.db.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def has(self,uid,activity):
        return self.db.execute("SELECT 1 FROM activities WHERE owner=? AND activity=?",(owner(uid),ident(activity))).fetchone() is not None
    def put(self,uid,activity,raw,series,*,retain_original=False):
        uid=owner(uid);activity=ident(activity)
        if type(retain_original) is not bool:raise InputError("retain_original boolean required")
        if not isinstance(raw,bytes):raise InputError("raw FIT bytes required")
        digest=hashlib.sha256(raw).hexdigest()
        if series.get("fit_sha256")!=digest:raise InputError("FIT digest mismatch")
        body={"series":series,"original_fit_base64":base64.b64encode(raw).decode() if retain_original else None}
        plain=canonical(body)
        if len(plain)>MAX_PLAIN:raise InputError("payload too large")
        nonce=os.urandom(12);payload=self.aead.encrypt(nonce,gzip.compress(plain,mtime=0),canonical([uid,activity,digest]))
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row=self.db.execute("SELECT sha FROM activities WHERE owner=? AND activity=?",(uid,activity)).fetchone()
            if row:
                if row[0]!=digest:raise InputError("activity digest conflict; existing row not overwritten")
                self.db.commit();return "existing"
            self.db.execute("INSERT INTO activities VALUES(?,?,?,?,?)",(uid,activity,digest,nonce,payload))
            self.db.commit();return "inserted"
        except Exception:self.db.rollback();raise
    def get(self,uid,activity):
        uid=owner(uid);activity=ident(activity)
        row=self.db.execute("SELECT sha,nonce,payload FROM activities WHERE owner=? AND activity=?",(uid,activity)).fetchone()
        if not row:return None
        digest,nonce,payload=row
        try:
            compressed=self.aead.decrypt(nonce,payload,canonical([uid,activity,digest]))
            with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f:plain=f.read(MAX_PLAIN+1)
            if len(plain)>MAX_PLAIN:raise InputError("payload too large")
            result=json.loads(plain)
        except Exception:raise InputError("encrypted record unreadable or damaged") from None
        if result["series"]["fit_sha256"]!=digest:raise InputError("stored digest mismatch")
        original=result.get("original_fit_base64")
        if original is not None and hashlib.sha256(base64.b64decode(original,validate=True)).hexdigest()!=digest:raise InputError("stored original digest mismatch")
        return result
    def delete(self,uid,activity):
        with self.db:
            r=self.db.execute("DELETE FROM activities WHERE owner=? AND activity=?",(owner(uid),ident(activity)))
        return r.rowcount==1
    def count(self,uid):
        return self.db.execute("SELECT count(*) FROM activities WHERE owner=?",(owner(uid),)).fetchone()[0]
    def bytes_used(self,uid):
        return self.db.execute("SELECT coalesce(sum(length(payload)),0) FROM activities WHERE owner=?",(owner(uid),)).fetchone()[0]
