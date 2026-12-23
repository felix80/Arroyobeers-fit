#!/usr/bin/env bash
# Controlled private 0.60.0 -> 0.90.0 upgrade. No database migration or unit changes.
set -Eeuo pipefail
umask 077

repo="$(git rev-parse --show-toplevel)"
cd "$repo"
py="$repo/backend/.venv/bin/python"
target=db900b93904896c42c5080fb99a882722fa3ff92
branch=develop/auditoria-176-177
api=arroyobeers-api.service
worker=arroyobeers-garmin-individual.service
backup=arroyobeers-backup.service
gtimer=arroyobeers-garmin-individual.timer
btimer=arroyobeers-backup.timer

test "$(git rev-parse --short=8 HEAD)" = dd1ad2b8
test -z "$(git status --porcelain)"
test -x "$py"
git fetch origin "$branch"
git merge-base --is-ancestor "$target" FETCH_HEAD
for unit in "$api" "$gtimer" "$btimer"; do
    systemctl is-active --quiet "$unit"
done
sudo -v

# Reproduce all EnvironmentFiles of each *installed* unit, including drop-ins.
# Never source shell files, print their contents, or put secrets on the command line.
run_like() {
    local unit="$1"; shift
    local files line file flag
    local -a props=()
    files="$(systemctl show "$unit" --no-pager --full --value -p EnvironmentFiles)"
    while IFS= read -r line; do
        [[ -n "$line" ]] || continue
        line="${line#EnvironmentFiles=}"
        if [[ "$line" =~ ^(.+)\ \(ignore_errors=(yes|no)\)$ ]]; then
            file="${BASH_REMATCH[1]}"
            flag="${BASH_REMATCH[2]}"
        else
            echo "Formato EnvironmentFiles no reconocido ($unit)." >&2; return 1
        fi
        if [[ "$file" != "$HOME/.config/arroyobeers-fit/"* || "$file" =~ [[:space:]] ]]; then
            echo "Archivo de entorno fuera de la configuración esperada ($unit)." >&2; return 1
        fi
        if [[ "$flag" == yes ]]; then file="-$file"; else test -f "$file" || return 1; fi
        props+=(-p "EnvironmentFile=$file")
    done <<< "$files"
    if (( ${#props[@]} == 0 )); then echo "Sin archivos de entorno ($unit)." >&2; return 1; fi
    sudo systemd-run --quiet --wait --pipe --collect \
        --uid="$(id -un)" --gid="$(id -gn)" \
        -p "WorkingDirectory=$repo/backend" -p UMask=0077 \
        --setenv=HOME="$HOME" "${props[@]}" "$py" manage.py "$@"
}

probe="$(cat <<'PY'
import json
from django.conf import settings
from training import garmin_credentials as vault
from training.infrastructure import queue_snapshot
try:
    if not settings.GARMIN_INDIVIDUAL_ENABLED or settings.DEBUG:
        raise ValueError()
    root, key = vault.storage()
    counts = queue_snapshot(root, key)
except Exception:
    raise SystemExit("Diagnóstico Garmin no disponible; no se modifica la configuración.") from None
print(json.dumps({"enabled": True, "public_api": bool(settings.PUBLIC_API_ONLY),
                  "queue_available": True, "counts": counts}, indent=2))
PY
)"

echo "=== PREVIO: CONFIGURACIÓN EFECTIVA DE API ==="
run_like "$api" shell -c "$probe"
echo "=== PREVIO: CONFIGURACIÓN EFECTIVA DEL TRABAJADOR ==="
run_like "$worker" shell -c "$probe"
run_like "$api" migrate --check

tmp="$(mktemp -d "$HOME/upgrade-090.XXXXXX")"
stage=preparacion
trap 'rc=$?; if [ "$rc" -ne 0 ]; then
    echo "Actualización interrumpida: $stage"
    echo "Directorio de seguridad: $tmp"
    if [ "$stage" = preparacion ]; then
        sudo systemctl start "$api" "$gtimer" "$btimer" || true
    fi
fi' EXIT

echo "=== PAUSAR TEMPORIZADORES Y ESPERAR TAREAS ==="
sudo systemctl stop "$gtimer" "$btimer"
for unit in "$worker" "$backup"; do
    for i in $(seq 1 120); do
        state=$(systemctl show "$unit" -p ActiveState --value)
        [ "$state" = inactive ] && break
        [ "$state" != failed ] || exit 1
        sleep 5
    done
    test "$state" = inactive
done
for unit in arroyobeers-garmin.timer arroyobeers-garmin.path arroyobeers-garmin.service; do
    state=$(systemctl show "$unit" -p ActiveState --value)
    case "$state" in
        inactive|failed) ;;
        *) echo "Unidad antigua no detenida: $unit"; exit 1 ;;
    esac
done
sudo systemctl stop "$api"

echo "=== COPIA DE SEGURIDAD VERIFICADA ==="
run_like "$backup" backup_database
shopt -s nullglob
copies=("$HOME"/backups-arroyobeers/automatic/auto-*.sqlite3)
test "${#copies[@]}" = 1
cp -- "${copies[0]}" "$tmp/pre-0.90.sqlite3"

stage=instalacion
echo "=== INSTALAR CANDIDATA 0.90.0 ==="
git checkout --detach "$target"
run_like "$api" check
run_like "$api" migrate --check
run_like "$api" shell -c 'from training.local_coach import VERSION; assert VERSION == "0.90.0"; print("Versión:", VERSION)'
run_like "$worker" shell -c "$probe"

echo "=== COMPROBAR API ==="
sudo systemctl start "$api"
ok=0
for i in $(seq 1 30); do
    if curl --noproxy '*' -fsS --max-time 3 \
        -H 'X-Forwarded-Proto: https' \
        http://127.0.0.1:8000/api/health/ \
        >"$tmp/health.json" 2>/dev/null &&
        "$py" -c 'import json,sys; assert json.load(open(sys.argv[1])) == {"status":"ok"}' "$tmp/health.json"; then
        ok=1; break
    fi
    sleep 2
done
test "$ok" = 1
echo "API: OK"

echo "=== AUDITORÍA DE INFRAESTRUCTURA Y COPIA TEMPORAL ==="
run_like "$api" audit_infrastructure --verify-restore | tee "$tmp/audit.json"
"$py" -c '
import json,sys
d=json.load(open(sys.argv[1]))
assert d["version"]=="0.90.0"
assert d["storage"]["activity_calendar_index"]
assert d["storage"]["workout_calendar_index"]
assert d["garmin_queue"]["available"]
assert d["garmin_queue"]["diagnostic_state"]=="ready"
assert d["backup"]["rehearsal"]["verified"]
assert d["backup"]["rehearsal"]["schema_exact"]
assert d["backup"]["rehearsal"]["temporary_copy_removed"]
assert d["backup"]["retained"]==1
print("Garmin, índices y recuperación de copia: OK")
' "$tmp/audit.json"

echo "=== RESTAURAR TEMPORIZADORES ==="
sudo systemctl start "$gtimer" "$btimer"
for unit in "$api" "$gtimer" "$btimer"; do
    printf '%s: ' "$unit"; systemctl is-active "$unit"
done
git rev-parse --short HEAD
rm -- "$tmp/pre-0.90.sqlite3" "$tmp/health.json" "$tmp/audit.json"
rmdir "$tmp"
echo "INSTALACIÓN 0.90.0 COMPLETADA"
