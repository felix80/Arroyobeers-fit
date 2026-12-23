import argparse,getpass,json,sys,warnings
from cycling_engine.metrics import InputError
from cycling_longitudinal.pilot import dates90
from cycling_longitudinal.transport import PilotTransport,PilotClient
from garmin_recovery.probe import ProbeError
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from .field import run_live

def main():
    p=argparse.ArgumentParser(description="Fase 24: validacion de campo agregada, sin prescribir")
    p.add_argument("--as-of",required=True);p.add_argument("--zone",default="Europe/Madrid")
    p.add_argument("--ftp-reference",type=float,required=True);p.add_argument("--hrmax-reference",type=float,required=True)
    p.add_argument("--consent-own-account",action="store_true",required=True)
    p.add_argument("--include-recovery-summary",action="store_true",help="Incluye medianas de salud agregadas en la salida")
    a=p.parse_args()
    try:
        dates90(a.as_of);ZoneInfo(a.zone)
        from cycling_engine.metrics import number
        number(a.ftp_reference,"FTP",minimum=1,maximum=3000);number(a.hrmax_reference,"HRmax",minimum=1,maximum=300)
        if not sys.stdin.isatty():raise InputError("interactive terminal required")
        with warnings.catch_warnings():
            warnings.simplefilter("error",getpass.GetPassWarning)
            key=getpass.getpass("Clave personal Garmin (sin eco): ").strip()
        if key.startswith("ApiKey "):key=key[7:].strip()
        t=PilotTransport(key);del key
        t._authenticate()
        print("Autenticacion correcta. Auditando FIT y datos de recuperacion de 90 dias...",file=sys.stderr,flush=True)
        r=run_live(PilotClient(t),1,1,a.as_of,a.zone,a.ftp_reference,a.hrmax_reference,consented=True,include_recovery_summary=a.include_recovery_summary)
        print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
        return 0
    except ProbeError as e:
        print(json.dumps({"status":"authentication_failed","http_status":e.code if type(e.code) is int and 100<=e.code<=599 else None}))
    except ZoneInfoNotFoundError:print("Instala tzdata en el entorno virtual.")
    except (InputError,ValueError,getpass.GetPassWarning,EOFError):print("Entrada invalida o contexto no disponible; no se muestran datos privados.")
    except Exception:print("Error de procesamiento; no se muestran datos privados.")
    return 1
if __name__=="__main__":sys.exit(main())
