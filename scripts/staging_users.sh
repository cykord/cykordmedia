bash 9<&0 <<'CYKORD_SETUP'
set +x
set -Eeuo pipefail
umask 077
trap 'echo "Stopped at line $LINENO. Check the last completed step before retrying." >&2' ERR
realm=cykord-staging
[[ ${KC_HOSTNAME%/} == https://cykord-staging-auth-phfya.ondigitalocean.app ]]
[[ $KC_DB_SCHEMA == keycloak ]]
work=$(mktemp -d)
cleanup() {
    if [[ -n ${tty_state:-} ]]; then stty "$tty_state" <&9 || true; fi
    rm -f "$work/auth"
    rmdir "$work"
}
trap cleanup EXIT
admin() {
    /opt/keycloak/bin/kcadm.sh "$@" --config "$work/auth"
}
# FD 9 preserves the console input before the heredoc replaces standard input.
if [[ ! -t 9 ]]; then
    echo 'No interactive console. Stop without entering passwords.' >&2
    exit 1
fi
secret() {
    tty_state=$(stty -g <&9)
    stty -echo <&9
    printf 'Enter %s (24-64 random letters and digits, hidden): ' "$2" >&2
    if ! IFS= read -r -u 9 "$1"; then
        echo 'Console input unavailable. Stopped.' >&2
        exit 1
    fi
    stty "$tty_state" <&9
    tty_state=
    echo >&2
    if [[ ! ${!1} =~ ^[a-zA-Z0-9]{24,64}$ ]]; then
        echo 'Invalid password format. Stopped.' >&2
        exit 1
    fi
}
welcome() {
    local body=${1:-}
    exec 3<>/dev/tcp/127.0.0.1/8080
    {
        printf '%s / HTTP/1.1\r\nHost: localhost:8080\r\nConnection: close\r\n' "${2:-GET}"
        if [[ -n $body ]]; then
            printf 'Cookie: WELCOME_STATE_CHECKER=%s\r\n' "$cookie"
            printf 'Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %s\r\n' "${#body}"
        fi
        printf '\r\n%s' "$body"
    } >&3
    timeout 10 cat <&3
    exec 3>&-
}
page=$(welcome)
secret bootstrap 'temporary cykord-bootstrap password'
if [[ $page == *'name="stateChecker"'* ]]; then
    cookie=$(sed -n 's/^Set-Cookie: WELCOME_STATE_CHECKER=\([^;]*\);.*/\1/p' <<<"$page")
    state=$(sed -n 's/.*name="stateChecker" type="hidden" value="\([^"]*\)".*/\1/p' <<<"$page")
    [[ $cookie =~ ^[a-zA-Z0-9_.=-]+$ && $state =~ ^[a-zA-Z0-9_.=-]+$ ]]
    result=$(welcome "username=cykord-bootstrap&password=$bootstrap&passwordConfirmation=$bootstrap&stateChecker=$state" POST)
    [[ $result == HTTP/1.1\ [23]* ]]
    echo 'Submitted the localhost first administrator form.'
fi
KC_CLI_PASSWORD="$bootstrap" admin config credentials --server http://localhost:8080 --realm master --user cykord-bootstrap
echo 'Private bootstrap login verified.'
admin get "realms/$realm" --fields realm,enabled | grep -q '"enabled" *: *true'
for username in staging-operator studio-demo; do
    existing=$(admin get users -r "$realm" -q "username=$username" -q exact=true --fields id)
    if [[ ${existing//[[:space:]]/} != '[]' ]]; then
        echo "Stopped. $username already exists or the query returned an unexpected result."
        exit 1
    fi
done
create_user() {
    local username=$1 actions=$2 password
    secret password "$username initial password"
    [[ $password != "$bootstrap" && $password != "${previous:-}" ]]
    previous=$password
    printf '{"username":"%s","enabled":true,"firstName":"Staging","lastName":"Trial","email":"%s@example.invalid","requiredActions":[%s],"credentials":[{"type":"password","temporary":true,"value":"%s"}]}' "$username" "$username" "$actions" "$password" |
        admin create users -r "$realm" -f - >/dev/null
    echo "Created $username without administrative grants."
}
create_user staging-operator '"UPDATE_PASSWORD","CONFIGURE_TOTP"'
create_user studio-demo '"UPDATE_PASSWORD"'
admin get users -r "$realm" -q username=staging-operator -q exact=true --fields username,requiredActions,totp
echo 'Enroll staging-operator MFA before any role assignment.'
CYKORD_SETUP
