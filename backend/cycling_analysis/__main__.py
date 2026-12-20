import argparse,json,sys
from . import analyze,InputError
def main():
    p=argparse.ArgumentParser(description="Análisis descriptivo de ciclismo sin conexión")
    p.add_argument("input",nargs="?",default="-")
    a=p.parse_args()
    try:
        if a.input=="-": data=json.load(sys.stdin)
        else:
            with open(a.input,encoding="utf-8") as f: data=json.load(f)
        print(json.dumps(analyze(data),ensure_ascii=False,indent=2,allow_nan=False))
        return 0
    except (InputError,OSError,json.JSONDecodeError) as e:
        print(json.dumps({"error":str(e),"prescription_enabled":False},ensure_ascii=False),file=sys.stderr)
        return 2
if __name__=="__main__": raise SystemExit(main())
