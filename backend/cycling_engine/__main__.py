"""Offline JSON command line: python -m cycling_engine input.json"""
import argparse,json,sys
from . import evaluate,InputError
def main():
    parser=argparse.ArgumentParser(description="Motor experimental ciclismo: entrada y salida JSON")
    parser.add_argument("input",nargs="?",default="-",help="Archivo JSON o - para stdin")
    args=parser.parse_args()
    try:
        if args.input=="-":payload=json.load(sys.stdin)
        else:
            with open(args.input,encoding="utf-8") as f:payload=json.load(f)
        result=evaluate(payload)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
        return 0
    except (InputError,json.JSONDecodeError,OSError) as exc:
        print(json.dumps({"error":str(exc),"prescription_enabled":False},ensure_ascii=False),file=sys.stderr)
        return 2
if __name__=="__main__":raise SystemExit(main())
