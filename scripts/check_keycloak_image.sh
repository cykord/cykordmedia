#!/usr/bin/env bash
# Local images only. No host ports, mounts, staging credentials or external routes.
set -euo pipefail
image=cykord-keycloak-parity:5be1f2c
host=private-cykord-staging-pg-fixture.db.ondigitalocean.com
issuer=https://cykord-staging-auth-fixture.ondigitalocean.app
net=$(docker network create --internal "kc-fixture-$$-$RANDOM")
db= auth= bad=
wrong=private-cykord-staging-pg-wrong.db.ondigitalocean.com
cleanup() {
    if [[ -n "$bad" ]]; then docker rm -fv "$bad" >/dev/null; fi
    if [[ -n "$auth" ]]; then docker rm -fv "$auth" >/dev/null; fi
    if [[ -n "$db" ]]; then docker rm -fv "$db" >/dev/null; fi
    docker network rm "$net" >/dev/null
}
trap cleanup EXIT
db=$(docker run -d --pull never --network "$net" --network-alias "$host" --network-alias "$wrong" \
    --tmpfs /var/lib/postgresql/data -e POSTGRES_PASSWORD=fixture-admin \
    -e POSTGRES_DB=keycloak_staging -e FIXTURE_HOST="$host" postgres:17 bash -ec '
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=fixture \
        -addext "subjectAltName=DNS:$FIXTURE_HOST" -keyout /tmp/key -out /tmp/crt
    chown postgres /tmp/key
    chmod 600 /tmp/key
    exec docker-entrypoint.sh postgres -p 25060 -c ssl=on \
        -c ssl_cert_file=/tmp/crt -c ssl_key_file=/tmp/key')
sql() { docker exec -i "$db" psql -XAtq -v ON_ERROR_STOP=1 -U postgres -p 25060 -d keycloak_staging "$@"; }
for i in {1..60}; do
    if docker exec "$db" pg_isready -h 127.0.0.1 -p 25060 -U postgres >/dev/null; then break; fi
    sleep 1
done
sql <<'SQL'
CREATE ROLE keycloak_app LOGIN PASSWORD 'fixture-only';
CREATE SCHEMA keycloak AUTHORIZATION keycloak_app;
SQL
bad=$(docker run -d --pull never --platform linux/amd64 --network "$net" --memory 2g \
    -e KC_HOSTNAME="$issuer" -e PG_PRIVATE_HOST="$wrong" -e KC_DB_PASSWORD=fixture-only \
    -e PG_CA_PEM="$(docker exec "$db" cat /tmp/crt)" "$image")
for i in {1..90}; do
    if [[ $(docker inspect -f '{{.State.Running}}' "$bad") == false ]]; then break; fi
    sleep 1
done
[[ $(docker inspect -f '{{.State.ExitCode}}' "$bad") != 0 ]]
docker logs "$bad" 2>&1 | grep -Ei 'hostname .*could not be verified|hostname .*not verified' >/dev/null
echo 'Verified JDBC rejected mismatched certificate hostname'
auth=$(docker run -d --pull never --platform linux/amd64 --network "$net" --memory 2g \
    -e KC_HOSTNAME="$issuer" -e PG_PRIVATE_HOST="$host" -e KC_DB_PASSWORD=fixture-only \
    -e PG_CA_PEM="$(docker exec "$db" cat /tmp/crt)" "$image")
docker run --rm --pull never -i --network "container:$auth" python:3.13-slim-bookworm python - <<'PY'
import http.client, json, time, urllib.parse
host = "cykord-staging-auth-fixture.ondigitalocean.app"
realm = "/realms/cykord-staging"
def get(path):
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=5)
    conn.request("GET", path, headers={"Host":host, "X-Forwarded-Proto":"https",
                                       "X-Forwarded-Port":"443","X-Forwarded-Host":host})
    r = conn.getresponse()
    body = r.read()
    if r.status == 302:
        body = urllib.parse.unquote_plus(r.getheader("Location", "")).encode()
    conn.close()
    return r.status, body

for _ in range(150):
    try:
        code, body = get(realm + "/.well-known/openid-configuration")
        if code == 200: break
    except OSError:
        pass
    time.sleep(1)
else:
    raise SystemExit("Discovery timeout")
assert json.loads(body)["issuer"] == "https://" + host + realm
params = dict(client_id="cykord-desktop",response_type="code",scope="openid",
              redirect_uri="http://127.0.0.1:54235/callback",state="fixture")
def login():
    return get(realm + "/protocol/openid-connect/auth?" + urllib.parse.urlencode(params))
status, body = login()
assert status in (302, 400) and b'code_challenge' in body, status
params.update(code_challenge="A"*43,code_challenge_method="S256")
status, body = login()
assert status == 200 and b'kc-form-login' in body, status
params["redirect_uri"]="https://untrusted.invalid/callback"
assert login()[0] == 400
print("Discovery issuer, PKCE login form and redirect rejection passed")
PY
[[ $(sql -c "SELECT count(*) BETWEEN 1 AND 5 AND bool_and(ssl) FROM pg_stat_activity JOIN pg_stat_ssl USING(pid) WHERE usename='keycloak_app'") == t ]]
[[ $(sql -c "SELECT count(*) FROM keycloak.user_entity") == 0 ]]
echo 'Verified encrypted PostgreSQL sessions, pool bounds and empty user store'
