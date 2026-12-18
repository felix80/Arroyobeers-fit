"""Small FIT workout encoder: timed steps, open or absolute W/bpm targets.
Based on Garmin's FIT Workout file/cookbook. No device-specific guarantees.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import struct
import unicodedata
from rest_framework.exceptions import ValidationError

INTENSITIES={"active":0,"rest":1,"warmup":2,"cooldown":3,"recovery":4,"interval":5}
TARGETS={"open":2,"heart_rate":1,"power":4}

def validate_steps(steps, minutes, *, allow_empty=True):
    if not isinstance(steps,list) or len(steps)>50 or (not steps and not allow_empty):
        raise ValidationError("Introduce entre 1 y 50 pasos temporizados para exportar FIT.")
    clean=[]
    total=0
    for step in steps:
        if not isinstance(step,dict) or set(step)!={"seconds","target","low","high","intensity"}:
            raise ValidationError("Cada paso requiere seconds, target, low, high e intensity.")
        seconds,target,low,high,intensity=(step[k] for k in ("seconds","target","low","high","intensity"))
        if type(seconds) is not int or not 1<=seconds<=86400:
            raise ValidationError("La duración de cada paso debe estar entre 1 y 86400 segundos.")
        if not isinstance(target,str) or target not in TARGETS or not isinstance(intensity,str) or intensity not in INTENSITIES:
            raise ValidationError("Tipo de objetivo o de intensidad inválido.")
        if target=="open":
            if low is not None or high is not None:
                raise ValidationError("Los pasos libres deben tener low y high nulos.")
        else:
            minimum,maximum=(1,2000) if target=="power" else (30,240)
            if type(low) is not int or type(high) is not int or not minimum<=low<=high<=maximum:
                raise ValidationError("Rango de objetivo absoluto inválido.")
        total+=seconds
        clean.append(dict(step))
    if clean and total!=minutes*60:
        raise ValidationError("La suma de los segundos de los pasos debe coincidir con la duración de la sesión.")
    return clean

def crc16(data):
    crc=0
    for byte in data:
        crc^=byte
        for _ in range(8):
            crc=(crc>>1)^(0xA001 if crc&1 else 0)
    return crc

def definition(local, global_id, fields):
    return bytes([0x40+local,0,0])+struct.pack("<HB",global_id,len(fields))+b"".join(bytes(field) for field in fields)

def encode_workout(workout):
    steps=validate_steps(workout.steps,workout.minutes,allow_empty=False)
    ident=sha256(json.dumps([workout.pk,workout.date.isoformat(),workout.title,steps],sort_keys=True,ensure_ascii=False).encode()).digest()
    serial=int.from_bytes(ident[:4],"little") or 1
    # Distinct names near the start for devices that truncate workout names; ASCII avoids split UTF-8 bytes.
    short=ident.hex()[:8]
    title=unicodedata.normalize("NFKD",workout.title).encode("ascii","ignore").decode()
    title=" ".join(title.split())
    name=(workout.date.strftime("%m%d")+"-"+short+" "+title)[:31].encode("ascii")
    # Garmin FIT epoch and stable actual creation time.
    epoch=datetime(1989,12,31,tzinfo=timezone.utc)
    created=int((workout.created_at-epoch).total_seconds())
    data=definition(0,0,[(0,1,0),(1,2,0x84),(2,2,0x84),(3,4,0x8c),(4,4,0x86)])
    data+=bytes([0])+struct.pack("<BHHII",5,255,0,serial,created)
    data+=definition(1,26,[(4,1,0),(6,2,0x84),(8,32,7)])
    data+=bytes([1])+struct.pack("<BH32s",2,len(steps),name)
    fields=[(254,2,0x84),(1,1,0),(2,4,0x86),(3,1,0),(4,4,0x86),(5,4,0x86),(6,4,0x86),(7,1,0)]
    data+=definition(2,27,fields)
    for i,step in enumerate(steps):
        target=step["target"]
        offset=1000 if target=="power" else 100 if target=="heart_rate" else 0
        low=(step["low"] or 0)+offset
        high=(step["high"] or 0)+offset
        data+=bytes([2])+struct.pack("<HBIBIIIB",i,0,step["seconds"]*1000,TARGETS[target],0,low,high,INTENSITIES[step["intensity"]])
    header=struct.pack("<BBHI4s",14,0x20,2160,len(data),b".FIT")
    header+=struct.pack("<H",crc16(header))
    body=header+data
    return body+struct.pack("<H",crc16(body)),f"{workout.date:%Y%m%d}-{short}.fit"
