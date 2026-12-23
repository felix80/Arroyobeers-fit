"""Read-only provider interface; automatic when invoked by a trusted server scheduler.
Compatible with historical PersonalGarminClient.search/download signatures.
"""
from datetime import date
from importlib.util import find_spec
from time import sleep
from cycling_engine.metrics import InputError
from .store import owner
from .normalize import decode
def external_id(value):
    if type(value) is int:value=str(value)
    if not isinstance(value,str) or not value.isascii() or not value.isdecimal() or not 1<=len(value)<=30:raise InputError("invalid Garmin activity ID")
    return value
def sync_window(client,store,*,expected_user_id,client_owner_id,zone_name,start=None,end=None,max_pages=25,
                attempts=2,decoder="fitdecode",retain_original=False,verify_existing=False,delay_seconds=0.25):
    uid=owner(expected_user_id)
    if owner(client_owner_id)!=uid:raise InputError("client is not bound to expected user")
    if (start is None)!=(end is None) or (start is not None and (type(start) is not date or type(end) is not date or start>end)):raise InputError("invalid date window")
    if type(max_pages) is not int or not 1<=max_pages<=5000:raise InputError("invalid max_pages")
    if type(attempts) is not int or not 1<=attempts<=3:raise InputError("invalid attempts")
    if type(retain_original) is not bool or type(verify_existing) is not bool:raise InputError("invalid storage policy")
    if not isinstance(delay_seconds,(int,float)) or not 0<=delay_seconds<=10:raise InputError("invalid retry delay")
    if decoder not in ("fitdecode","subset"):raise InputError("invalid decoder")
    if decoder=="fitdecode" and find_spec("fitdecode") is None:raise InputError("fitdecode dependency missing; no downloads attempted")
    # Errors are counted without logging provider messages/URLs/credentials.
    out={"status":"partial","pages":0,"seen":0,"inserted":0,"existing":0,"failed":0,"timer_review_required":0,
         "retry_count":0,"enumeration_complete":False,"failures":[]}
    def call(fn,*args):
        for i in range(attempts):
            try:return fn(*args)
            except Exception:
                if i+1==attempts:raise
                out["retry_count"]+=1
                if delay_seconds:sleep(delay_seconds*(i+1))
    seen=set();offset=0
    for _ in range(max_pages):
        try:page=call(client.search,start,end,offset,20)
        except Exception:out["failures"].append({"reason":"search_failed"});break
        out["pages"]+=1
        if not isinstance(page,list) or len(page)>20 or any(not isinstance(v,dict) for v in page):
            out["failures"].append({"reason":"page_invalid"});break
        if not page:
            out["enumeration_complete"]=True;break
        try:ids=[external_id(v.get("activityId")) for v in page]
        except InputError:out["failures"].append({"reason":"page_invalid_id"});break
        if len(set(ids))!=len(ids) or set(ids)&seen:
            out["failures"].append({"reason":"pagination_repeated"});break
        for activity in ids:
            seen.add(activity);out["seen"]+=1
            if store.has(uid,activity) and not verify_existing:
                out["existing"]+=1;continue
            try:
                raw=call(client.download,activity)
            except Exception:
                out["failed"]+=1;out["failures"].append({"reason":"download_failed","activity_id":activity});continue
            try:series=decode(raw,zone_name,decoder=decoder)
            except (InputError,ValueError,TypeError):
                out["failed"]+=1;out["failures"].append({"reason":"decode_rejected","activity_id":activity});continue
            # Explicit query date check in local timezone, no assumption provider returned correct range.
            if start is not None and not start.isoformat()<=series["local_date"]<=end.isoformat():
                out["failed"]+=1;out["failures"].append({"reason":"activity_outside_window","activity_id":activity});continue
            try:status=store.put(uid,activity,raw,series,retain_original=retain_original)
            except InputError:
                out["failed"]+=1;out["failures"].append({"reason":"storage_conflict_or_validation","activity_id":activity});continue
            out[status]+=1
            if not series["timer_verified"]:out["timer_review_required"]+=1
        offset+=len(page)
    if not out["enumeration_complete"] and not any("activity_id" not in v for v in out["failures"]):
        out["failures"].append({"reason":"page_limit_reached"})
    if out["enumeration_complete"] and not out["failures"]:out["status"]="enumeration_complete"
    return out
