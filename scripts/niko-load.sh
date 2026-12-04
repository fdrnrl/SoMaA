#!/usr/bin/env bash
set -euo pipefail

# Импортируем в ту же локальную СоМаА, что и ОГЭ.
state=${XDG_STATE_HOME:-$HOME/.local/state}/somaa-oge
if [[ ! -r $state/env ]] || ! pg_isready -q -h 127.0.0.1 -p 15439; then
    echo "Сначала запустите локальную базу СоМаА командой make oge-up." >&2
    exit 1
fi
source "$state/env"
export SMA_LOADER_PASSWORD SMA_DB_HOST=127.0.0.1 SMA_DB_PORT=15439 POSTGRES_DB=somaa_oge
exec flock "$state/niko-load.lock" "$1" -m sma.loader.niko_snapshot
