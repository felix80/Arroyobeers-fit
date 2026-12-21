import argparse,getpass,json,sys,warnings
from pathlib import Path
from .pilot import dates90,run_live,activity_days,read_files,audit
from .transport import PilotClient,PilotTransport
from garmin_recovery.probe import ProbeError
from cycling_engine.metrics import InputError
def main():
    p=argparse.ArgumentParser(description="Diagnóstico local de 90 días sin exportar valores diarios")
    p.add_argument("--as-of",required=True);p.add_argument("--zone",default="Europe/Madrid")
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--consent-own-account",action="store_true")
    mode.add_argument("--offline-fit-dir")
    a=p.parse_args()
    dates90(a.as_of)
    if a.consent_own_account:
        if not sys.stdin.isatty():p.error("Use terminal interactivo; no introduzca la clave en una línea de comandos")
        with warnings.catch_warnings():
            warnings.simplefilter("error",getpass.GetPassWarning)
            try:key=getpass.getpass("Clave personal Garmin (no se mostrará): ")
            except getpass.GetPassWarning:p.error("No es posible introducir la clave sin eco de forma segura")
        transport=PilotTransport(key)
        try:transport._authenticate()
        except ProbeError as e:
            print(json.dumps({"status":"authentication_failed","http_status":e.code if e.code in (401,403,404,429,500,502,503) else None,"personal_data_rows_exported":False}))
            return
        r=run_live(PilotClient(transport),1,1,a.as_of,a.zone,consented=True)
        r["mode"]="live_personal_unvalidated_schema"
    else:
        directory=Path(a.offline_fit_dir)
        if not directory.is_dir():p.error("Directorio FIT no válido")
        files=sorted(p for p in directory.iterdir() if p.suffix.lower()==".fit")
        if not 1<=len(files)<=300:p.error("Se requieren 1–300 FIT")
        r=audit(a.as_of,activity_days(read_files(files),a.as_of,a.zone))
        r["mode"]="offline_no_wellness"
    print(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False))
if __name__=="__main__":
    try:main()
    except InputError:raise SystemExit("Entrada o formato inválido; no se muestran datos privados.")
