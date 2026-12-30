#!/usr/bin/env bash
# Copy only the migrated test schema. All writes occur in a throwaway, offline container.
set -euo pipefail
cd "$(dirname "$0")/.."
test_db() {
    docker compose exec -T test-db "$@" -U cykord_test -d cykord_test
}
revision=$(test_db psql -XAt -v ON_ERROR_STOP=1 -c 'SELECT version_num FROM alembic_version')
if [[ "$revision" != 0001_identity ]]; then
    echo "Expected test schema 0001_identity. Review the recovery fixture." >&2
    exit 1
fi
test_db pg_dump --schema-only --no-owner --no-privileges |
    docker run --rm -i --network none --user postgres --entrypoint bash \
        --tmpfs /tmp:rw,mode=1777 postgres:17 -euc '
    export PGHOST=/tmp
    export PGDATA=/tmp/cluster
    initdb --auth-local=trust --auth-host=reject > /dev/null
    pg_ctl -o "-k /tmp -h \"\"" -l /tmp/postgres.log -w start >/dev/null
    createdb source_db
    createdb restored_db
    psql -Xq -v ON_ERROR_STOP=1 -d source_db >/dev/null
    psql -Xq -v ON_ERROR_STOP=1 -d source_db -c "$1"
    pg_dump --format=custom --no-owner --no-privileges -d source_db -f /tmp/sample.dump
    started=$(date +%s%3N)
    pg_restore --single-transaction --exit-on-error --no-owner --no-privileges \
        --dbname=restored_db /tmp/sample.dump
    psql -Xq -v ON_ERROR_STOP=1 -d restored_db -c "$2"
    elapsed=$(($(date +%s%3N) - started))
    # A deliberately over-permissive copy must fail the same authorization check.
    psql -Xq -v ON_ERROR_STOP=1 -d restored_db -c "
        INSERT INTO identity.user_roles (user_id, role_id)
        SELECT u.id, r.id FROM identity.users u CROSS JOIN identity.roles r
        ON CONFLICT DO NOTHING"
    if psql -Xq -v ON_ERROR_STOP=1 -d restored_db -c "$2" 2>/tmp/rejection; then
        echo "Extra access went undetected" >&2
        exit 1
    fi
    grep -q "Expected only the authorized user" /tmp/rejection
    echo "Negative control passed: extra access detected."
    echo "Restore and checks passed in ${elapsed} ms. Synthetic archive: $(stat -c %s /tmp/sample.dump) bytes."
    pg_ctl -w stop >/dev/null
' recovery "$(cat scripts/recovery_seed.sql)" "$(cat scripts/recovery_verify.sql)"
