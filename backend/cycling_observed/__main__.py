import argparse,json
from pathlib import Path
from .observed import run_pilot
def main():
    p=argparse.ArgumentParser(description="Diagnóstico agregado local, sin datos individuales.")
    p.add_argument("directory",type=Path);p.add_argument("--zone",required=True)
    a=p.parse_args()
    print(json.dumps(run_pilot(sorted(a.directory.glob("*.fit")),a.zone),indent=2,ensure_ascii=False,allow_nan=False))
if __name__=="__main__":main()
