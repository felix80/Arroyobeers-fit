import argparse,json,sys
from . import replan,replan_native,InputError
def main():
    parser=argparse.ArgumentParser(description="Replanificación independiente, sin escrituras")
    parser.add_argument("input")
    parser.add_argument("--native-owner-id",type=int)
    args=parser.parse_args()
    try:
        with open(args.input,encoding="utf-8") as f:d=json.load(f)
        if args.native_owner_id is None:r=replan(d)
        else:r=replan_native(d["snapshot"],args.native_owner_id,d["planning"],d["verified_days"],d["context"],d["previous_plan"],d["review"])
        print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
        return 0
    except (InputError,OSError,json.JSONDecodeError,TypeError,KeyError,OverflowError) as e:
        print(json.dumps({"error":str(e),"prescription_enabled":False},ensure_ascii=False),file=sys.stderr)
        return 2
if __name__=="__main__":raise SystemExit(main())
