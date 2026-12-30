#!/bin/sh
set -eu
export APP_ENV=test CHECK_LOCAL_DB=1
alembic -c apps/web/alembic.ini upgrade head
alembic -c apps/web/alembic.ini downgrade base
alembic -c apps/web/alembic.ini upgrade head
python -m pytest -q apps/web/tests
