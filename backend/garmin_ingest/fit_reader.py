"""Conservative FIT binary subset and optional full fitdecode adapter.
No guessed values. Unsupported structures are rejected by the subset.
"""
from datetime import datetime,timezone
from io import BytesIO
from struct import unpack_from
from hashlib import sha256
from cycling_engine.metrics import InputError
MAX_FIT_BYTES=24*1024*1024
FIT_EPOCH=631065600
class FitRejected(InputError):pass
def crc16(data):
    crc=0
    for b in data:
        crc^=b
        for _ in range(8):crc=(crc>>1)^0xA001 if crc&1 else crc>>1
    return crc
def check_fit(raw):
    if not isinstance(raw,bytes) or not 14<=len(raw)<=MAX_FIT_BYTES:raise FitRejected("FIT size/type rejected")
    h=raw[0]
    if h not in (12,14) or raw[8:12]!=b".FIT":raise FitRejected("FIT header rejected")
    n=int.from_bytes(raw[4:8],"little")
    if n<=0 or h+n+2!=len(raw):raise FitRejected("FIT length mismatch or chained file")
    if h==14:
        v=int.from_bytes(raw[12:14],"little")
        if v and crc16(raw[:12])!=v:raise FitRejected("FIT header CRC mismatch")
    if crc16(raw[:-2])!=int.from_bytes(raw[-2:],"little"):raise FitRejected("FIT file CRC mismatch")
    return h,h+n
# Message and standard field numbers from FIT protocol/profile; only explicit scalar types.
KNOWN={0:{0:("type",0,1)},18:{253:("timestamp",134,4),2:("start_time",134,4),5:("sport",0,1),6:("sub_sport",0,1),7:("total_elapsed_time",134,4),8:("total_timer_time",134,4),16:("avg_heart_rate",2,1),18:("avg_cadence",2,1),20:("avg_power",132,2),34:("normalized_power",132,2),48:("total_work",134,4),25:("first_lap_index",132,2),26:("num_laps",132,2)},
        19:{253:("timestamp",134,4),2:("start_time",134,4),7:("total_elapsed_time",134,4),8:("total_timer_time",134,4)},
        20:{253:("timestamp",134,4),3:("heart_rate",2,1),4:("cadence",2,1),7:("power",132,2)},
        21:{253:("timestamp",134,4),0:("event",0,1),1:("event_type",0,1)}}
NAMES={0:"file_id",18:"session",19:"lap",20:"record",21:"event"}
def iter_subset(raw):
    pos,end=check_fit(raw);defs={}
    def take(n):
        nonlocal pos
        if n<0 or pos+n>end:raise FitRejected("FIT truncated message")
        v=raw[pos:pos+n];pos+=n;return v
    while pos<end:
        tag=take(1)[0]
        if tag&128:raise FitRejected("compressed timestamp requires fitdecode")
        if tag&16:raise FitRejected("reserved FIT header bit")
        local=tag&15
        if tag&64:
            if tag&32:raise FitRejected("developer fields require fitdecode")
            reserved,arch=take(2)
            if reserved or arch not in (0,1):raise FitRejected("FIT definition architecture")
            order="big" if arch else "little";g=int.from_bytes(take(2),order)
            n=take(1)[0];fields=[]
            for _ in range(n):
                f,size,typ=take(3)
                if size==0:raise FitRejected("zero length field")
                if any(old[0]==f for old in fields):raise FitRejected("duplicate field")
                fields.append((f,size,typ))
            defs[local]=(g,order,fields)
        else:
            if tag&32 or local not in defs:raise FitRejected("FIT data message without valid definition")
            g,order,fields=defs[local];out={}
            for f,size,typ in fields:
                data=take(size)
                if g not in KNOWN or f not in KNOWN[g]:continue
                name,expected_typ,expected_size=KNOWN[g][f]
                if (typ,size)!=(expected_typ,expected_size):raise FitRejected("unexpected scalar FIT field format")
                v=int.from_bytes(data,order)
                if v==(1<<(size*8))-1:continue
                if name in ("timestamp","start_time"):v+=FIT_EPOCH
                if name in ("total_elapsed_time","total_timer_time"):v/=1000
                out[name]=v
            if g in NAMES:yield NAMES[g],out
def iter_fitdecode(raw):
    check_fit(raw)
    try:import fitdecode
    except ImportError as e:raise FitRejected("fitdecode dependency not installed; no silent fallback") from e
    allowed={name:{v[0] for v in KNOWN[num].values()} for num,name in NAMES.items()}
    try:
        headers=0
        with fitdecode.FitReader(BytesIO(raw),check_crc=fitdecode.CrcCheck.RAISE,error_handling=fitdecode.ErrorHandling.RAISE) as reader:
            for frame in reader:
                if isinstance(frame,fitdecode.FitHeader):headers+=1
                if not isinstance(frame,fitdecode.FitDataMessage) or frame.name not in allowed:continue
                d={}
                for name in allowed[frame.name]:
                    val=frame.get_value(name,fallback=None)
                    if isinstance(val,datetime):
                        if val.tzinfo is None:raise FitRejected("timestamp has no timezone")
                        val=val.timestamp()
                        if not val.is_integer():raise FitRejected("fractional timestamp")
                        val=int(val)
                    if val is not None:d[name]=val
                yield frame.name,d
        if headers!=1:raise FitRejected("not exactly one FIT header")
    except FitRejected:raise
    except Exception as e:raise FitRejected("fitdecode rejected the file") from e
