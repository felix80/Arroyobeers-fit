#!/bin/bash
# Ejecutar como felix con el SHA completo verificado como único argumento.
set -euo pipefail
umask 077
cd "$HOME/arroyobeers-fit"
target=${1:?Indica el commit de destino}
old=$(git rev-parse HEAD)
[[ "$old" == 239c9a291df2821efeeff6048e7b8eb80b8fe380 ]]
[[ "$target" =~ ^[0-9a-f]{40}$ ]]
git merge-base --is-ancestor "$old" "$target"
git diff --exit-code "$old" "$target" -- backend/requirements.txt
test -z "$(git status --porcelain)"
test "$(id -un)" = felix
cfg=$HOME/.config/arroyobeers-fit
api=arroyobeers-api.service
timers=(arroyobeers-garmin-individual.timer arroyobeers-backup.timer)
for unit in "$api" "${timers[@]}"; do systemctl is-active --quiet "$unit"; done
for unit in arroyobeers-garmin.timer arroyobeers-garmin.path; do
  test "$(systemctl show -p ActiveState --value "$unit")" = inactive
done
sudo -v
bk=$(mktemp -d "$HOME/backups-arroyobeers/fase43.XXXXXX")
manage43() {
  sudo systemd-run --wait --pipe --collect -p User=felix -p UMask=0077 \
    -p "WorkingDirectory=$PWD/backend" -p "EnvironmentFile=$cfg/server.env" \
    -p "EnvironmentFile=$cfg/api.env" -p "EnvironmentFile=$cfg/garmin-individual.env" \
    --setenv="HOME=$HOME" --setenv="BK=$bk" "$PWD/backend/.venv/bin/python" manage.py "$@"
}
switched=0
restore_services() {
  if [[ $switched == 1 ]]; then git switch --detach "$old" || return 1; fi
  sudo systemctl start "$api" "${timers[@]}"
}
trap restore_services EXIT
sudo systemctl stop "${timers[@]}"
for unit in arroyobeers-garmin-individual.service arroyobeers-backup.service arroyobeers-garmin.service; do
  case "$(systemctl show -p ActiveState --value "$unit")" in
    inactive|failed) ;;
    *) echo "Espera a que termine $unit y vuelve a intentarlo."; exit 1 ;;
  esac
done
sudo systemctl stop "$api"
manage43 shell -c '
import os
from pathlib import Path
from training.maintenance import snapshot
from django.conf import settings
db=settings.DATABASES["default"]
if db["ENGINE"]!="django.db.backends.sqlite3": raise SystemExit(1)
print("Copia verificada",snapshot(db["NAME"],Path(os.environ["BK"]),prefix="fase43"))
'
git switch --detach "$target"
switched=1
manage43 check
manage43 migrate training 0018 --noinput
manage43 migrate --check
manage43 shell -c '
from training.models import Workout,ScientificPlanBaseline,ActivitySeries
from datetime import timedelta
from django.utils import timezone
from training.garmin_personal import load_config
from django.contrib.auth import get_user_model
from training.adaptive_coach import archived_notice
u=get_user_model().objects.get(username=load_config()["username"])
d=timezone.localdate()
w=d+timedelta(days=7-d.weekday())
rows=list(Workout.objects.filter(user=u,date__range=(w,w+timedelta(days=6))).values("date"))
b=ScientificPlanBaseline.objects.filter(user=u,week_start=w,superseded_at=None).first()
print("Series FIT de la cuenta:",ActivitySeries.objects.filter(activity__user=u).count())
print("Proxima semana:",w,"Sesiones:",len(rows),"Referencia:",bool(b))
if b: print(archived_notice(b,rows))
'
switched=0
restore_services
trap - EXIT
curl --retry 10 --retry-connrefused --retry-delay 2 --max-time 8 -fsS \
  -H 'X-Forwarded-Proto: https' http://127.0.0.1:8000/api/health/
echo
systemctl is-active "$api" "${timers[@]}"
git rev-parse --short HEAD
