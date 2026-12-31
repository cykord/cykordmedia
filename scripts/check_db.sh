#!/bin/sh
set -eu
export APP_ENV=test CHECK_LOCAL_DB=1
alembic -c apps/web/alembic.ini upgrade head
alembic -c apps/web/alembic.ini downgrade base
alembic -c apps/web/alembic.ini upgrade head
# Profile grant tests need an empty cluster independent of the Alembic cycle.
set +x
MAPPING_TRIAL_PASSWORD=$(python -c 'import secrets; print(secrets.token_hex(32))')
export MAPPING_TRIAL_PASSWORD
trial=$(POSTGRES_PASSWORD="$MAPPING_TRIAL_PASSWORD" docker run --rm -d \
    --tmpfs /var/lib/postgresql/data -p 127.0.0.1::5432 \
    -e POSTGRES_USER=trial -e POSTGRES_DB=cykord_test -e POSTGRES_PASSWORD postgres:17)
trap 'docker stop -t 5 "$trial" >/dev/null' EXIT
trap 'exit 1' HUP INT TERM
binding=$(docker port "$trial" 5432/tcp)
case "$binding" in
    127.0.0.1:*) export MAPPING_TRIAL_PORT="${binding##*:}" ;;
    *) echo "Expected loopback-only PostgreSQL trial" >&2; exit 1 ;;
esac
attempt=0
until docker exec "$trial" pg_isready -q -h 127.0.0.1 -U trial -d cykord_test; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 30 ] || exit 1
    sleep 1
done
python -m pytest -q apps/web/tests
