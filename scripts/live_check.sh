#!/bin/sh
# Local smoke test. Never export server credentials to the desktop process.
set -eu
port=${CYKORD_SMOKE_PORT:-5187}
.venv-web/bin/python - "$port" <<'PYTHON'
import socket
import sys

port = sys.argv[1]
if not port.isdecimal() or not 1 <= int(port) <= 65535:
    raise SystemExit("Invalid loopback port")
with socket.socket() as listener:
    try:
        listener.bind(("127.0.0.1", int(port)))
    except OSError:
        raise SystemExit("Smoke port unavailable. Set CYKORD_SMOKE_PORT to a free port.") from None
PYTHON
(
    set -a
    . ./.env
    set +a
    exec .venv-web/bin/gunicorn --chdir apps/web --bind "127.0.0.1:$port" wsgi:application
) &
server=$!
trap 'kill -TERM "$server" 2>/dev/null || true; wait "$server" || true' EXIT
attempt=0
until curl -fsS "http://127.0.0.1:$port/api/v1/health" 2>/dev/null; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 20 ] || exit 1
    sleep 0.5
done
kill -0 "$server"
unset SECRET_KEY DATABASE_URL DEV_DB_PASSWORD TEST_DB_PASSWORD R2_SECRET_ACCESS_KEY R2_ACCESS_KEY_ID
CYKORD_API_ORIGIN="http://127.0.0.1:$port" studio-env/bin/python scripts/smoke.py
