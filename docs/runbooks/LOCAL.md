# Local foundation runbook

Run from the repository root on macOS with Python 3.13, a running Docker engine and Compose v2. Commands assume a trusted checkout and a private local workstation. Use synthetic data only. Do not set DATABASE_URL or source production credentials.

## First setup

Skip creation steps for existing environments. The initializer exclusively creates .env and refuses to overwrite it. Keep the generated values private. Changing the development password in that file does not rotate an initialized database.

```sh
python3 -m venv .venv-web
.venv-web/bin/python -m pip install --upgrade pip
.venv-web/bin/python -m pip install -r apps/web/requirements-dev.txt
python3 -m venv studio-env
studio-env/bin/python -m pip install --upgrade pip
studio-env/bin/python -m pip install -r apps/desktop/requirements-dev.txt
python3 scripts/init_env.py
docker compose up -d --wait
(
  set -a
  . ./.env
  set +a
  .venv-web/bin/alembic -c apps/web/alembic.ini upgrade head
)
```

Use the non-dot-prefixed studio-env on this Mac. Files inside the original dot-prefixed desktop environment repeatedly acquired Finder hidden flags. Qt then skipped platform plugins even though the libraries existed. If Qt fails to initialize, inspect the flags with `ls -lO studio-env/lib/python*/site-packages/PySide6/Qt/plugins/platforms` and recreate the environment in a directory without hidden flags.

## Start and stop

Terminal one runs the local API. Leave the desktop in a separate terminal without server secrets.

```sh
docker compose up -d --wait
(
  set -a
  . ./.env
  set +a
  .venv-web/bin/gunicorn --chdir apps/web --bind 127.0.0.1:5187 wsgi:application
)
```

Terminal two runs the desktop UI. The optional CYKORD_API_ORIGIN accepts an HTTPS origin or HTTP loopback. The overview checks API liveness. Cancellation discards an in-flight result while the worker finishes its request. The HTTPX timeout is four seconds per network operation.

```sh
studio-env/bin/python apps/desktop/main.py
```

Close the window and press Ctrl+C in terminal one to stop Gunicorn. Use `docker compose stop` when finished. Development data persists in a named volume on port 55432. Stopping test-db clears its in-memory data on port 55433. Restore its schema with the checks below. Avoid deleting the development volume. Local Compose accounts are bootstrap users, unsuitable for deployment.

## Verification

The live check uses 5187 by default. If it is busy, set CYKORD_SMOKE_PORT to a free loopback port. The check refuses an occupied port to avoid testing an unrelated process.

To test a fresh copy beside running services, use a separate shell and a fresh checkout without local secrets. Before first setup export a unique COMPOSE_PROJECT_NAME plus distinct DEV_DB_PORT and TEST_DB_PORT values. Keep the same exports for migrations, verification and cleanup. Use a fresh .env generated in that copy. For example, if these ports are available, run the following before the first setup commands.

```sh
export COMPOSE_PROJECT_NAME=cykord-rehearsal
export DEV_DB_PORT=56542 TEST_DB_PORT=56543 CYKORD_SMOKE_PORT=15187
```

Use the verification commands below without manually starting Gunicorn. The smoke script starts and stops its own server. The port overrides apply to local profiles only. Run the desktop tests without any server secrets in the environment.

The migration check **drops and recreates identity and audit tables only in the disposable test database**. Never store durable data there.

```sh
docker compose up -d --wait
(
  . .venv-web/bin/activate
  set -a
  . ./.env
  set +a
  sh scripts/check_db.sh
)
QT_QPA_PLATFORM=offscreen studio-env/bin/python -m pytest -q apps/desktop/tests
.venv-web/bin/ruff check .
.venv-web/bin/ruff format --check apps scripts
.venv-web/bin/python -m pip check
studio-env/bin/python -m pip check
sh scripts/live_check.sh
```

The check script also creates a disposable PostgreSQL 17 container for the six profile grant tests. It uses a random loopback port, a generated password and temporary storage. It stops the container on exit. Running pytest directly without the trial skips these six cases.

Expect all tests to pass and the final client check to print Connected. Without CHECK_LOCAL_DB=1 three web integration tests are skipped. The default local configuration has no login provider or default user. The test login helper is registered only inside pytest. Missing credentials return 401. No real R2 requests occur.

If setup fails, inspect `docker compose ps`, port availability and the selected Docker context. Do not publish rendered Compose config or logs containing secrets. For migration failure, stop writers, inspect the revision with Alembic current in the same environment, and review a forward fix. Development downgrades are disabled. See the [recovery drill and staging rehearsal](RECOVERY.md) for isolated restore checks and staging prerequisites.

## Optional integrations

For the installed development realm, use the [Keycloak launch commands](KEYCLOAK.md) instead of the plain API and desktop launchers above.

Leave these unset for the default test suite. Keep real provider secrets out of local tests. Never source the web environment in the desktop shell.

| Process | Variables | Purpose |
|---|---|---|
| Web | API_ISSUER, API_AUDIENCE, API_JWKS_URL | Exact HTTPS issuer and trusted HTTPS key set URL, plus an API audience distinct from the desktop client ID. All three required together. |
| Desktop | CYKORD_CLIENT_ID, CYKORD_AUTHORIZE_URL, CYKORD_TOKEN_URL, CYKORD_SCOPE | Public client ID, two approved HTTPS endpoints and a space-separated scope. No client secret. Configure the API audience on the provider. |
| Desktop | CYKORD_API_ORIGIN | Use a trusted HTTPS API origin for real identities. Default HTTP loopback is for isolated testing. |
| Web | R2_ACCOUNT_ID, R2_PRIVATE_BUCKET, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY | Server-only bucket-scoped credentials for private GET signing. All four required together. Never print a signed URL. |

The verifier uses [PyJWT key retrieval](https://pyjwt.readthedocs.io/en/stable/usage.html) with RS256, required issuer, audience, subject, issuance and expiration claims. An active identity row and users.read_self permission remain mandatory. The desktop uses an ephemeral IPv4 loopback port and waits up to two minutes. It restores a saved access token through the current-user API. On expiry sign in again. No refresh token is stored. Sign out removes the local credential only.

The [R2 signer](https://developers.cloudflare.com/r2/api/s3/presigned-urls/) is an internal adapter. Pass it to PrivateStorage with a trusted server-side authorization resolver. No gallery route is enabled. The [opt-in R2 check](RECOVERY.md#private-r2-verification) requires separate authorization. Default expiry is 60 seconds, maximum 120. Verify denial, permitted retrieval and expiry against an approved staging object before use.

## Dependency checks

Upgrade pip in each fresh environment before installing requirements. To check the installed public package versions on the Python 3.13 macOS setup, run these commands. The audit queries public advisory data.

```sh
python3 -m venv .venv-audit
.venv-audit/bin/python -m pip install --upgrade pip pip-audit
.venv-audit/bin/pip-audit --path .venv-web/lib/python3.13/site-packages
.venv-audit/bin/pip-audit --path studio-env/lib/python3.13/site-packages
```

## API request limits

The Phase 01 Flask app counts requests before authorization by client IP and endpoint in a rolling 60-second window. These starting limits are per worker. Requests admitted to the endpoint count even when authorization later fails. Requests refused at the limit do not extend the window.

| Bucket | Requests |
|---|---:|
| Health | 120 |
| Current profile | 60 |
| Browser logout | 10 |
| Unmatched and other API v1 requests | 60 |

HTTP 429 uses the standard JSON error, X-Request-ID, no-store and an integer Retry-After in seconds. Clients should wait that long. Each bucket holds at most 4,096 IP addresses. New addresses wait when all slots are active. The worker releases expired entries on the next request. Restarts reset counts. Clients behind NAT can share a budget. Before scaling to multiple workers or replicas, adopt an approved shared limiter or validated edge control.

The default RATE_LIMIT_SOURCE=peer uses the transport address. Forwarded headers are ignored. Use RATE_LIMIT_SOURCE=digitalocean only after verifying that requests must pass through trusted App Platform ingress and it replaces the [client IP header](https://docs.digitalocean.com/support/where-can-i-find-the-client-ip-address-of-a-request-connecting-to-my-app/). Invalid or missing addresses fall back to the peer. Confirm health probes and different clients retain their own budgets before rollout. Never trust a header from a direct public client.

Run `.venv-web/bin/python -m pytest -q apps/web/tests/test_rate_limit.py` from the root. The tests simulate time and concurrent access without calling hosted services. A local single-worker Gunicorn check can use 61 anonymous profile reads from one loopback client, followed by a health read and another profile read after 61 seconds. Expect 60 denials with 401, then 429, health 200 and finally 401.
