"""Fixed-origin optional local personal API transport. No credentials in files."""
import json,re,zipfile,http.client
from io import BytesIO
from urllib.parse import urlencode
from urllib.request import Request
from urllib.error import HTTPError,URLError
from garmin_recovery.probe import ProbeTransport,ProbeError,HOST
from garmin_recovery.wellness import PersonalHealthAdapter
from garmin_ingest.fit_reader import MAX_FIT_BYTES
from garmin_ingest.sync import external_id
from cycling_engine.metrics import InputError

def unpack_fit(raw):
    if not isinstance(raw,bytes) or len(raw)>MAX_FIT_BYTES:raise InputError("download size")
    if raw[8:12]==b".FIT":return raw
    try:
        with zipfile.ZipFile(BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)>20:raise InputError("too many archive members")
            files=[i for i in infos if not i.is_dir() and i.filename.lower().endswith(".fit")]
            if len(files)!=1 or files[0].file_size>MAX_FIT_BYTES or files[0].flag_bits&1:raise InputError("single bounded FIT required")
            with z.open(files[0]) as f:out=f.read(MAX_FIT_BYTES+1)
            if len(out)>MAX_FIT_BYTES:raise InputError("FIT too large")
            return out
    except (zipfile.BadZipFile,RuntimeError,OSError,NotImplementedError) as e:raise InputError("activity archive rejected") from None

class PilotTransport(ProbeTransport):
    def _request(self,path,method,auth,limit):
        if not path.startswith("/download-service/files/activity/"):
            return super()._request(path,method,auth,limit)
        req=Request(HOST+path,method=method,headers={"Authorization":auth,"Accept":"*/*"})
        try:
            with self.opener.open(req,timeout=30) as resp:
                data=resp.read(limit+1)
                if not data or len(data)>limit:raise ProbeError()
                return data
        except HTTPError as e:
            code=e.code;e.close();raise ProbeError(code) from None
        except (URLError,TimeoutError,OSError,ValueError,http.client.HTTPException):raise ProbeError() from None
    def _get(self,path,limit):
        if not (re.fullmatch(r"/activitylist-service/activities/search/activities\?start=\d{1,3}&limit=20&startDate=\d{4}-\d{2}-\d{2}&endDate=\d{4}-\d{2}-\d{2}&activityType=cycling",path)
                or re.fullmatch(r"/download-service/files/activity/[0-9]{1,30}",path)):
            return super()._get(path,limit)
        if not self.token:self._authenticate()
        try:return self._request(path,"GET","Bearer "+self.token,limit)
        except ProbeError as e:
            if e.code!=401:raise
            self._authenticate()
            return self._request(path,"GET","Bearer "+self.token,limit)

class PilotClient(PersonalHealthAdapter):
    def search(self,start,end,offset,limit):
        if type(offset) is not int or not 0<=offset<=300 or limit!=20:raise InputError("invalid pagination")
        return self.get("/activitylist-service/activities/search/activities",{"start":offset,"limit":20,"startDate":str(start),"endDate":str(end),"activityType":"cycling"})
    def download(self,activity_id):
        aid=external_id(activity_id)
        if int(aid)<=0:raise InputError("invalid id")
        return unpack_fit(self.client._get("/download-service/files/activity/"+aid,MAX_FIT_BYTES))
