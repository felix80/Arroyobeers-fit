"""Optional explicit personal-account capability probe. No raw metrics, secrets or files output.
Requires the user to run it in their own trusted environment with consent.
"""
import argparse,getpass,json,re,http.client
from urllib.request import build_opener,Request,HTTPRedirectHandler,ProxyHandler
from urllib.error import HTTPError,URLError
from .wellness import PersonalHealthAdapter,fetch_recovery,date_range
from cycling_engine.metrics import InputError
HOST="https://personal.connectapi.garmin.com"
TOKEN="/personalapitoken-service/personal-api/personal-api-key/token"
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
class ProbeError(Exception):
    def __init__(self,code=None):self.code=code;super().__init__("Garmin request failed")
class ProbeTransport:
    def __init__(self,key):
        if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_./+\-=]{12,512}",key):raise InputError("invalid key format")
        self.key=key;self.token=None;self.opener=build_opener(ProxyHandler({}),NoRedirect())
    def _request(self,path,method,auth,limit):
        req=Request(HOST+path,method=method,headers={"Authorization":auth,"Accept":"*/*" if method=="POST" else "application/json"},data=b"" if method=="POST" else None)
        try:
            with self.opener.open(req,timeout=30) as resp:
                data=resp.read(limit+1)
                if not data or len(data)>limit:raise ProbeError()
                return data
        except HTTPError as e:
            code=e.code;e.close();raise ProbeError(code) from None
        except (URLError,TimeoutError,OSError,ValueError,http.client.HTTPException):raise ProbeError() from None
    def _authenticate(self):
        raw=self._request(TOKEN,"POST","ApiKey "+self.key,16384)
        try:t=raw.decode("ascii").strip()
        except UnicodeError:raise ProbeError() from None
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",t):raise ProbeError()
        self.token=t
    def _get(self,path,limit):
        # Capability probe only, fixed allowed resource paths; no caller-controlled origin.
        patterns=[r"/sleep-service/sleep/dailySleepSummariesByDate\?startDate=\d{4}-\d{2}-\d{2}&endDate=\d{4}-\d{2}-\d{2}",
            r"/hrv-service/hrv/daily/\d{4}-\d{2}-\d{2}/\d{4}-\d{2}-\d{2}",
            r"/usersummary-service/v2/dailysummaries\?startDate=\d{4}-\d{2}-\d{2}&endDate=\d{4}-\d{2}-\d{2}"]
        if not any(re.fullmatch(p,path) for p in patterns):raise InputError("path not allowed")
        if not self.token:self._authenticate()
        try:return self._request(path,"GET","Bearer "+self.token,limit)
        except ProbeError as e:
            if e.code!=401:raise
            self._authenticate()
            return self._request(path,"GET","Bearer "+self.token,limit)
def main():
    p=argparse.ArgumentParser(description="Personal Garmin API: solo diagnóstico agregado de sueño/VFC/FC. No guarda datos.")
    p.add_argument("--start",required=True);p.add_argument("--end",required=True);p.add_argument("--as-of",required=True)
    p.add_argument("--consent-own-account",action="store_true",required=True);a=p.parse_args()
    date_range(a.start,a.end,a.as_of)
    key=getpass.getpass("Clave personal Garmin (no se mostrará): ")
    try:
        report=fetch_recovery(PersonalHealthAdapter(ProbeTransport(key)),1,1,a.start,a.end,a.as_of,consented=a.consent_own_account)
        print(json.dumps({"requested_days":len(report["days"]),"sources":report["sources"],"no_raw_values":True},indent=2))
    except (InputError,ProbeError):print(json.dumps({"status":"probe_failed","no_raw_values":True}))
if __name__=="__main__":main()
