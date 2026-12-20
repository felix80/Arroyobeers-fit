import argparse,json
from pathlib import Path
from .metadata import run_metadata_pilot
def main():
    p=argparse.ArgumentParser(description="Diagnóstico agregado FIT locales autorizados; no accede a Garmin.")
    p.add_argument("directory",type=Path);a=p.parse_args()
    print(json.dumps(run_metadata_pilot(sorted(a.directory.glob("*.fit"))),indent=2,ensure_ascii=False,allow_nan=False))
if __name__=="__main__":main()
