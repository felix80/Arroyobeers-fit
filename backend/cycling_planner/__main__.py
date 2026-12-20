import argparse,json,sys
from . import plan,plan_native,InputError
def main():
    parser=argparse.ArgumentParser(description="Planificador deportivo independiente: solo borradores")
    parser.add_argument("input")
    parser.add_argument("--native-owner-id",type=int)
    args=parser.parse_args()
    try:
        with open(args.input,encoding="utf-8") as f:raw=json.load(f)
        if args.native_owner_id is None:r=plan(raw)
        else:r=plan_native(raw["snapshot"],args.native_owner_id,raw["planning"],raw["verified_days"],raw["context"])
        print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
        return 0
    except (InputError,OSError,json.JSONDecodeError,KeyError,TypeError) as e:
        print(json.dumps({"error":str(e),"prescription_enabled":False},ensure_ascii=False),file=sys.stderr)
        return 2
if __name__=="__main__":raise SystemExit(main())
