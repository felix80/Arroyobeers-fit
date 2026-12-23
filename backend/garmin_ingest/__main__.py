"""Offline diagnostic CLI only (not the automatic production connector)."""
import argparse,json,sys
from pathlib import Path
from .normalize import decode
from cycling_engine.metrics import InputError
from .fit_reader import MAX_FIT_BYTES
def main():
    p=argparse.ArgumentParser(description="Diagnóstico local FIT, sin conexión o almacenamiento")
    p.add_argument("fit");p.add_argument("--timezone",required=True);p.add_argument("--decoder",choices=("fitdecode","subset"),default="fitdecode")
    a=p.parse_args()
    try:
        with open(a.fit,"rb") as f:raw=f.read(MAX_FIT_BYTES+1)
        result=decode(raw,a.timezone,decoder=a.decoder)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False));return 0
    except (InputError,OSError,ValueError) as e:
        print(json.dumps({"error":"FIT diagnostic rejected","prescription_enabled":False}),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
