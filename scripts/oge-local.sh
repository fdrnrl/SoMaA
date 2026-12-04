#!/usr/bin/env bash
# Локальный учебный стенд, Ubuntu 24.04 / WSL2 с systemd.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
action=$1
python=$(realpath -ms "$2")
backend=$(realpath -m "$OGE_BACKEND")
state=${XDG_STATE_HOME:-$HOME/.local/state}/somaa-oge
pgbin=/usr/lib/postgresql/16/bin
api_unit=somaa-oge-api.service
loader_unit=somaa-oge-loader.service
config="$root/config/platforms.oge-local.yaml"
umask 077
mkdir -p "$state"
exec 9>"$state/launch.lock"
flock -x 9

if [[ $action == down ]]; then
    for unit in "$loader_unit" "$api_unit"; do
        if systemctl --user is-active --quiet "$unit"; then systemctl --user stop "$unit"; fi
    done
    if "$pgbin/pg_ctl" -D "$state/pgdata" status >/dev/null 2>&1; then
        "$pgbin/pg_ctl" -D "$state/pgdata" -w stop
    fi
    exit 0
fi

if [[ ! -x $python || ! -f $backend/app/routers/giac.py || ! -x $pgbin/initdb ]]; then
    echo "Нужны окружение СоМаА (make install), PostgreSQL 16 и папка oge-backend (OGE_BACKEND)." >&2
    exit 1
fi
if [[ ! -f $state/env ]]; then
    staging=$(mktemp "$state/env.XXXXXX")
    for key in POSTGRES_PASSWORD SMA_LOADER_PASSWORD SMA_READER_PASSWORD SMA_APP_PASSWORD \
               GIAC_EXPORT_TOKEN GIAC_PSEUDONYM_SECRET JWT_SECRET METRICS_TOKEN SEED_PASSWORD; do
        printf '%s=%s\n' "$key" "$(openssl rand -hex 32)" >> "$staging"
    done
    mv "$staging" "$state/env"
fi
set -a
source "$state/env"
export SMA_DB_HOST=127.0.0.1 SMA_DB_PORT=15439 POSTGRES_DB=somaa_oge POSTGRES_USER=sma_owner
export OGE_API_TOKEN=$GIAC_EXPORT_TOKEN
export DATABASE_URL="sqlite+aiosqlite:///$state/oge.sqlite" ENVIRONMENT=development
set +a
loader_args=(-m sma.loader.run --config "$config" --platform OGE)
start_loader() {
    systemd-run --user --collect --unit="$loader_unit" --working-directory="$root" \
        --setenv=SMA_DB_HOST --setenv=SMA_DB_PORT --setenv=POSTGRES_DB --setenv=POSTGRES_USER \
        --setenv=POSTGRES_PASSWORD --setenv=SMA_LOADER_PASSWORD --setenv=SMA_APP_PASSWORD \
        --setenv=SMA_READER_PASSWORD --setenv=OGE_API_TOKEN "$python" "${loader_args[@]}"
}
if [[ $action == load ]]; then
    if systemctl --user is-active --quiet "$loader_unit"; then
        systemctl --user stop "$loader_unit"
        trap start_loader EXIT
    fi
    "$python" "${loader_args[@]}" --once
    exit 0
fi
[[ $action == up ]]

if [[ ! -d $state/pgdata ]]; then
    "$pgbin/initdb" -D "$state/pgdata" -U "$POSTGRES_USER" --auth=scram-sha-256 \
        --pwfile=<(printf '%s\n' "$POSTGRES_PASSWORD") >/dev/null
fi
if ! "$pgbin/pg_ctl" -D "$state/pgdata" status >/dev/null; then
    "$pgbin/pg_ctl" -D "$state/pgdata" -l "$state/postgres.log" \
        -o "-h 127.0.0.1 -p $SMA_DB_PORT -k '$state'" -w start 9>&-
fi
pg=(--host="$SMA_DB_HOST" --port="$SMA_DB_PORT" --username="$POSTGRES_USER")
if [[ $(PGPASSWORD="$POSTGRES_PASSWORD" psql "${pg[@]}" -d postgres -Atc \
    "SELECT 1 FROM pg_database WHERE datname='somaa_oge'") != 1 ]]; then
    PGPASSWORD="$POSTGRES_PASSWORD" createdb "${pg[@]}" "$POSTGRES_DB"
fi
"$python" db/migrate.py

if ! systemctl --user is-active --quiet "$api_unit"; then
    cd "$backend"
    if [[ ! -x .venv/bin/python ]]; then python3.12 -m venv .venv; fi
    .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
    .venv/bin/alembic upgrade head
    .venv/bin/python -m scripts.seed
    systemd-run --user --collect --unit="$api_unit" --working-directory="$backend" \
        --setenv=DATABASE_URL --setenv=ENVIRONMENT --setenv=GIAC_EXPORT_TOKEN \
        --setenv=GIAC_PSEUDONYM_SECRET --setenv=JWT_SECRET --setenv=METRICS_TOKEN \
        "$backend/.venv/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port 8011
    cd "$root"
fi
for ((i=0; i<30; i++)); do
    if curl -fsS -o /dev/null http://127.0.0.1:8011/openapi.json 2>/dev/null; then break; fi
    sleep 1
done
systemctl --user is-active --quiet "$api_unit"
if ! systemctl --user is-active --quiet "$loader_unit"; then
    "$python" "${loader_args[@]}" --once
    start_loader
fi
echo "ОГЭ: http://127.0.0.1:8011/docs · СоМаА: somaa_oge на 127.0.0.1:15439"
