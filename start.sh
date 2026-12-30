#!/bin/bash
set -euo pipefail
umask 077
[[ ${KC_HOSTNAME:-} =~ ^https://cykord-staging-auth-[a-z0-9-]+\.ondigitalocean\.app/?$ ]] || {
    echo "Expected the assigned staging HTTPS URL" >&2
    exit 1
}
[[ ${PG_PRIVATE_HOST:-} =~ ^private-cykord-staging-pg[-a-z0-9.]*\.db\.ondigitalocean\.com$ ]] || {
    echo "Expected private staging database hostname" >&2
    exit 1
}
: "${KC_DB_PASSWORD:?Missing database password}" "${PG_CA_PEM:?Missing database CA}"
printf '%s\n' "$PG_CA_PEM" > /tmp/cluster.crt
unset PG_CA_PEM
export KC_DB_URL="jdbc:postgresql://${PG_PRIVATE_HOST}:25060/keycloak_staging?sslmode=verify-full&sslrootcert=/tmp/cluster.crt&connectTimeout=5"
# Private egress is assigned after app creation. Give the operator time to allow it.
for (( i=0; i<60; i++ )); do
    if (exec 3<>"/dev/tcp/$PG_PRIVATE_HOST/25060") 2>/dev/null; then
        exec /opt/keycloak/bin/kc.sh start --optimized --import-realm
    fi
    sleep 3
done
echo "Check private database network access" >&2
exit 1
