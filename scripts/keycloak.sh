#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
  up|stop|ps)
    command=$1
    shift
    if [ "$command" = up ]; then set -- -d; fi
    exec docker compose --env-file .local/keycloak/admin.env -f compose.keycloak.yml "$command" "$@"
    ;;
  api|link)
    set -a
    . ./.env
    . ./.local/keycloak/web.env
    set +a
    export API_JWKS_CA="$PWD/$API_JWKS_CA"
    if [ "$1" = link ]; then exec .venv-web/bin/python scripts/link_demo.py; fi
    exec .venv-web/bin/gunicorn --chdir apps/web --bind 127.0.0.1:5187 wsgi:application
    ;;
  desktop|check|desktop-check)
    unset SECRET_KEY DEV_DB_PASSWORD TEST_DB_PASSWORD DATABASE_URL R2_SECRET_ACCESS_KEY R2_ACCESS_KEY_ID
    set -a
    . ./.local/keycloak/desktop.env
    set +a
    export CYKORD_API_ORIGIN=http://127.0.0.1:5187
    if [ "$1" = desktop-check ]; then export PYTHONPATH="$PWD/apps/desktop"; exec studio-env/bin/python scripts/desktop_check.py; fi
    if [ "$1" = check ]; then exec studio-env/bin/python scripts/keycloak_check.py; fi
    exec studio-env/bin/python apps/desktop/main.py
    ;;
  *) echo "Usage: sh scripts/keycloak.sh up|stop|ps|link|api|desktop|check|desktop-check"; exit 2 ;;
esac
