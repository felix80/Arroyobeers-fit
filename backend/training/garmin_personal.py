"""One-owner pilot using the documented Garmin Connect Personal API.

No browser/session automation, third-party accounts or multi-user API keys.
Summary fields are persisted normally; optional archive callback receives FIT in memory.
"""
import json
import re
import stat
import http.client
import zlib
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone as utc
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from urllib import request, error, parse
from zipfile import ZipFile, BadZipFile
from django.db import transaction
from django.utils import timezone
from .fit_import import decode_activity, FitImportError, MAX_FIT_BYTES
from .models import Activity

BASE = "https://personal.connectapi.garmin.com"
TOKEN = "/personalapitoken-service/personal-api/personal-api-key/token"
SEARCH = "/activitylist-service/activities/search/activities"
CONFIG = Path.home() / ".config" / "arroyobeers-fit" / "garmin-personal.json"
MAX_ZIP = 12 * 1024 * 1024

class GarminError(Exception):
    pass

class GarminTransientError(GarminError):
    pass

class GarminFileError(GarminError):
    pass

class GarminHTTPError(GarminError):
    def __init__(self, code, retry_after=None):
        self.code=code
        self.retry_after=retry_after
        super().__init__(f"Garmin respondió HTTP {code}. Revisa la clave o reintenta más tarde.")

def retry_after_seconds(value, now=None):
    if not isinstance(value,str) or len(value)>128:return None
    try:
        if value.isascii() and value.isdigit():return min(int(value),86401)
        when=parsedate_to_datetime(value)
        if when.tzinfo is None:return None
        return min(86401,max(0,int((when-(now or datetime.now(utc.utc))).total_seconds())+1))
    except (ValueError,TypeError,OverflowError):return None


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def load_config(path=CONFIG):
    try:
        # Owner-controlled private file, never read from a repository or HTTP endpoint.
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise GarminError("El archivo de configuración debe ser privado (chmod 600).")
        if info.st_size > 8192:
            raise GarminError("Archivo de configuración no válido.")
        data=json.loads(path.read_text())
        if set(data)!={"username","api_key"} or not isinstance(data["username"],str) or not valid_key(data["api_key"]):
            raise GarminError("Configuración Garmin no válida.")
        return data
    except (OSError,ValueError,TypeError):
        raise GarminError("Configura primero la API personal en esta Raspberry.") from None

def valid_key(key):
    return isinstance(key,str) and 20<=len(key)<=4096 and key.isascii() and all(33<=ord(c)<=126 for c in key)

def activity_id(value):
    if type(value) not in (str,int):
        raise GarminError("Identificador de actividad no reconocido.")
    value=str(value)
    if not re.fullmatch(r"[1-9][0-9]{0,31}",value):
        raise GarminError("Identificador de actividad no válido.")
    return value

class PersonalAPI:
    def __init__(self,key):
        if not valid_key(key):
            raise GarminError("Clave personal no válida.")
        self.key=key
        self.token=None
        self.opener=request.build_opener(NoRedirect())
    def _fetch(self,path,*,method="GET",authorization,limit):
        req=request.Request(BASE+path,method=method,headers={"Authorization":authorization,"Accept":"*/*"},data=b"" if method=="POST" else None)
        try:
            with self.opener.open(req,timeout=30) as resp:
                data=resp.read(limit+1)
        except error.HTTPError as exc:
            code=exc.code
            retry=retry_after_seconds(exc.headers.get("Retry-After")) if exc.headers else None
            exc.close()
            raise GarminHTTPError(code,retry) from None
        except (OSError,error.URLError,TimeoutError,ValueError,http.client.HTTPException):
            raise GarminTransientError("No se pudo contactar con Garmin por HTTPS.") from None
        if not data or len(data)>limit:
            raise GarminError("Respuesta Garmin vacía o demasiado grande.")
        return data
    def authenticate(self):
        raw=self._fetch(TOKEN,method="POST",authorization="ApiKey "+self.key,limit=16384)
        try:
            token=raw.decode("ascii").strip()
        except UnicodeError:
            raise GarminError("Respuesta de autenticación no válida.") from None
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",token):
            raise GarminError("Garmin no devolvió un token válido.")
        self.token=token
    def _get(self,path,limit):
        if not self.token:
            self.authenticate()
        try:
            return self._fetch(path,authorization="Bearer "+self.token,limit=limit)
        except GarminHTTPError as exc:
            if exc.code!=401:
                raise
            self.authenticate()
            return self._fetch(path,authorization="Bearer "+self.token,limit=limit)
    def search(self,start,end,offset,limit=20):
        params={"start":offset,"limit":limit,"activityType":"cycling"}
        if start is not None:
            params["startDate"]=start.isoformat()
        if end is not None:
            params["endDate"]=end.isoformat()
        q=parse.urlencode(params)
        raw=self._get(SEARCH+"?"+q,2*1024*1024)
        try:
            items=json.loads(raw)
        except (ValueError,UnicodeError):
            raise GarminError("Listado de Garmin no reconocido.") from None
        if not isinstance(items,list) or len(items)>limit or any(not isinstance(item,dict) for item in items):
            raise GarminError("Formato de listado Garmin inesperado.")
        return items
    def download(self,identifier):
        raw=self._get("/download-service/files/activity/"+activity_id(identifier),MAX_ZIP)
        return unpack_fit(raw)

def unpack_fit(raw):
    if len(raw)>MAX_ZIP:
        raise GarminFileError("Descarga demasiado grande.")
    if raw[8:12]==b".FIT":
        if len(raw)>MAX_FIT_BYTES:
            raise GarminFileError("FIT demasiado grande.")
        return raw
    try:
        with ZipFile(BytesIO(raw)) as archive:
            members=[i for i in archive.infolist() if not i.is_dir()]
            fits=[i for i in members if i.filename.lower().endswith(".fit")]
            if len(members)>30 or len(fits)!=1 or fits[0].file_size>MAX_FIT_BYTES:
                raise GarminFileError("ZIP Garmin sin un único FIT válido o demasiado grande.")
            # Read only one entry into memory; never extract paths to disk.
            with archive.open(fits[0]) as stream:
                data=stream.read(MAX_FIT_BYTES+1)
            if len(data)>MAX_FIT_BYTES:
                raise GarminFileError("FIT demasiado grande.")
            return data
    except (BadZipFile,RuntimeError,OSError,NotImplementedError,ValueError,zlib.error):
        raise GarminFileError("Archivo Garmin incompatible o corrupto.") from None

def sync(client,user,days=14,max_pages=25,backfill_power=False,progress=None,backfill_hr=False,on_progress=None,series_capture=None,progress_every=5):
    """Recent window or, with days=None, every cycling page without a date filter."""
    full=days is None
    if not full and (not 1<=days<=365 or not 1<=max_pages<=50):
        raise GarminError("Intervalo o límite de páginas incorrecto.")
    # Full traversal terminates at the first empty page, not at a fixed year or page count.
    end=None if full else timezone.localdate()
    start=None if full else end-timedelta(days=days-1)
    result={"imported":0,"linked":0,"existing":0,"skipped":0}
    if backfill_power:
        result["enriched"]=0
    if backfill_hr:
        result["hr_enriched"]=0
    if series_capture is not None:
        result.update(series_inserted=0,series_existing=0,series_failed=0)

    def archive(activity, raw):
        if series_capture is not None:
            try:
                status=series_capture(activity,raw)
                result["series_"+status]+=1
            except Exception:
                result["series_failed"]+=1

    seen=set()
    offset=0
    pages=0
    while full or pages<max_pages:
        pages+=1
        if full and pages>5000:
            raise GarminError("Límite de seguridad de páginas alcanzado; historial parcial.")
        entries=client.search(start,end,offset,20)
        if not entries:
            return result
        identities=[activity_id(entry.get("activityId")) for entry in entries]
        if len(set(identities))!=len(identities) or seen.intersection(identities):
            raise GarminError("Paginación Garmin repetida; sincronización parcial.")
        known={a.garmin_activity_id:a for a in Activity.objects.filter(user=user,garmin_activity_id__in=identities)}
        for entry,identity in zip(entries,identities):
            if on_progress is not None and len(seen)%progress_every==0:
                on_progress(dict(result))
            if progress is not None:
                progress(f"Garmin: procesadas {len(seen)} actividades; importadas {result['imported']}; existentes {result['existing']}.")
            seen.add(identity)
            existing=known.get(identity)
            if existing is not None:
                need_power=backfill_power and existing.power_summary is None
                need_hr=backfill_hr and existing.heart_rate_summary is None
                if need_power or need_hr:
                    try:
                        raw=client.download(identity)
                        values=decode_activity(raw)
                    except (FitImportError,GarminFileError):
                        result["skipped"]+=1
                        continue
                    if values["file_digest"] != existing.file_digest:
                        result["skipped"]+=1
                        continue
                    if need_power:
                        Activity.objects.filter(pk=existing.pk,power_summary__isnull=True).update(power_summary=values["power_summary"])
                        result["enriched"]+=1
                    if need_hr:
                        Activity.objects.filter(pk=existing.pk,heart_rate_summary__isnull=True).update(heart_rate_summary=values["heart_rate_summary"])
                        result["hr_enriched"]+=1
                    archive(existing,raw)
                result["existing"]+=1
                continue
            try:
                raw=client.download(identity)
                values=decode_activity(raw)
            except GarminHTTPError as exc:
                if exc.code not in (404,410):raise
                result["skipped"]+=1
                continue
            except (FitImportError,GarminFileError):
                result["skipped"]+=1
                continue
            if not full and not start<=values["date"]<=end:
                result["skipped"]+=1
                continue
            values["source"]="garmin"
            name=entry.get("activityName")
            if isinstance(name,str):
                name=" ".join(name.split())[:150]
                if name:
                    values["title"]=name
            digest=values.pop("file_digest")
            with transaction.atomic():
                # Also match an earlier manual FIT import, without overwriting its FTP.
                activity,created=Activity.objects.get_or_create(user=user,file_digest=digest,defaults={**values,"garmin_activity_id":identity})
                if created:
                    result["imported"]+=1
                elif activity.garmin_activity_id is None:
                    activity.garmin_activity_id=identity
                    activity.source="garmin"
                    activity.power_summary=values["power_summary"]
                    activity.heart_rate_summary=values["heart_rate_summary"]
                    activity.save(update_fields=["garmin_activity_id","source","power_summary","heart_rate_summary"])
                    result["linked"]+=1
                elif activity.garmin_activity_id==identity:
                    result["existing"]+=1
                else:
                    result["skipped"]+=1
            if activity.garmin_activity_id==identity:
                archive(activity,raw)
        if on_progress is not None:
            on_progress(dict(result))
        if not full and len(entries)<20:
            return result
        offset+=len(entries)
    raise GarminError("Se alcanzó el límite de páginas; sincronización parcial. Amplía --max-pages o reduce --days.")
