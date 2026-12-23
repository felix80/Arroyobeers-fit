import argparse,json,sys
from . import build_report,InputError
def main():
    p=argparse.ArgumentParser(description="Adaptador local de resúmenes Arroyobeers-Fit")
    p.add_argument("input");p.add_argument("--owner-id",required=True,type=int)
    a=p.parse_args()
    try:
        with open(a.input,encoding="utf-8") as f:raw=json.load(f)
        print(json.dumps(build_report(raw,a.owner_id),ensure_ascii=False,indent=2,allow_nan=False))
        return 0
    except (InputError,OSError,json.JSONDecodeError) as e:
        print(json.dumps({"error":str(e),"prescription_enabled":False},ensure_ascii=False),file=sys.stderr)
        return 2
if __name__=="__main__":raise SystemExit(main())
