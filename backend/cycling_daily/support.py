"""Native decision helpers; extracted unchanged to avoid importing unrelated protocols."""
from hashlib import sha256
import json
def hash_obj(x):return sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def quality(profile):
    valid={};concerns=[]
    for s in profile.get("test_series",[]):
        c=s.get("comparison")
        if s["status"]=="comparable_by_attestation" and c:
            valid[s["id"]]=s
            if (s["kind"]=="power_test" and c["interpretation"]=="below_negative_declared_margin") or (s["kind"] in ("submax_power_hr","submax_hr_only") and c["interpretation"]=="above_declared_margin"):
                concerns.append(s["id"])
    return valid,concerns
