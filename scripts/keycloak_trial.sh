#!/bin/sh
# Only ephemeral loopback services. Never connect to an existing realm or database.
set -eu
set +x
cd "$(dirname "$0")/.."
umask 077
unset DATABASE_URL PGHOST PGSERVICE PGOPTIONS PGPASSFILE DEV_DB_PASSWORD
export PATH="$PWD/.venv-web/bin:$PATH"
export PYTHONPATH="$PWD/apps/web:$PWD"
mkdir -p .local
work=$(mktemp -d "$PWD/.local/identity-trial.XXXXXX")
cleanup() {
    if [ -n "${kc:-}" ]; then docker stop -t 5 "$kc" >/dev/null; fi
    if [ -n "${pg:-}" ]; then docker stop -t 5 "$pg" >/dev/null; fi
    python -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$work"
}
kc=''
pg=''
trap cleanup EXIT
trap 'exit 1' INT TERM HUP
python - "$work" <<'PY'
import sys
from pathlib import Path
from scripts import keycloak_setup
keycloak_setup.HOME = Path(sys.argv[1])
keycloak_setup.certificate()
PY
export TRIAL_CA="$work/tls/localhost.pem"
random_password() { python -c 'import secrets;print(secrets.token_urlsafe(36))'; }
TEST_DB_PASSWORD=$(random_password)
KC_BOOTSTRAP_ADMIN_PASSWORD=$(random_password)
export APP_ENV=test TEST_DB_PASSWORD KC_BOOTSTRAP_ADMIN_PASSWORD
pg=$(POSTGRES_PASSWORD="$TEST_DB_PASSWORD" docker run --pull=never --rm -d \
    --tmpfs /var/lib/postgresql/data -p 127.0.0.1::5432 -e POSTGRES_PASSWORD \
    -e POSTGRES_USER=cykord_test -e POSTGRES_DB=cykord_test postgres:17)
kc=$(docker run --pull=never --rm -d -p 127.0.0.1::8443 --log-driver none \
    -e KC_BOOTSTRAP_ADMIN_USERNAME=trial-admin -e KC_BOOTSTRAP_ADMIN_PASSWORD \
    -v "$work/tls:/tls:ro" quay.io/keycloak/keycloak:26.8.4 start \
    --db=dev-mem --hostname-strict=false --http-enabled=false \
    --https-certificate-file=/tls/localhost.pem --https-certificate-key-file=/tls/localhost.key)
port() {
    addr=$(docker port "$1" "$2/tcp")
    case "$addr" in 127.0.0.1:*) echo "${addr##*:}" ;; *) exit 1 ;; esac
}
TEST_DB_PORT=$(port "$pg" 5432)
TRIAL_PORT=$(port "$kc" 8443)
export TEST_DB_PORT TRIAL_PORT
for i in $(seq 1 60); do
    if curl -fs --noproxy '*' --max-time 2 --cacert "$TRIAL_CA" \
        "https://127.0.0.1:$TRIAL_PORT/realms/master/.well-known/openid-configuration" >/dev/null; then
        alembic -c apps/web/alembic.ini upgrade 0001_identity
        python -m scripts.keycloak_trial
        exit 0
    fi
    [ "$(docker inspect -f '{{.State.Running}}' "$kc")" = true ] || exit 1
    sleep 1
done
echo 'Local identity trial startup timed out.' >&2
exit 1
