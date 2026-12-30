# Proposed system architecture

One modular monolith serves three interfaces. Flask blueprints handle public pages, portal and staff content administration. The API exposes versioned JSON. Both entry paths invoke the same application services, which enforce authorization and own transaction boundaries. Domain repositories issue parameterized SQLAlchemy queries. Integrations translate external messages into validated commands.

```mermaid
flowchart LR
  Visitor[Public website] -->|HTTPS| Web[Jinja and Flask blueprints]
  Client[Client portal] -->|HTTPS session| Web
  Staff[Desktop Qt Widgets] --> Worker[Qt workers and HTTPX]
  Worker -->|HTTPS bearer| API[Flask API v1]
  Web --> Services[Domain services and access checks]
  API --> Services
  Services --> DB[(PostgreSQL)]
  Services -->|Authorize and verify| Objects[(Private R2)]
  Worker -->|Scoped direct upload| Objects
  Client -->|Expiring download| Objects
  Worker --> Local[(Local SSD or NAS)]
  Worker --> Cache[(SQLite cache and outbox)]
  Providers[External providers] -->|Verified callbacks| API
  Services -->|Server credentials| Providers
```

## Boundaries and failure handling

- DigitalOcean App Platform runs Gunicorn and Flask. Managed PostgreSQL owns identities, business state, storage references and audit records. Each domain owns its writes. Cross-domain changes go through services in a single transaction when possible.
- Separate public portfolio derivatives from private proofs and documents. Cache only approved public assets at the CDN. Private pages and grants bypass shared caches. Flask checks entitlement before granting a specific object operation and again before publication. Never put signing credentials on clients.
- Keep RAW, footage, editing projects and proxies on configurable local SSD/NAS roots. Qt workers process files and signal progress. SQLite keeps only authorized cache, outbox and a separate transfer queue. Scope by user and device. Remove protected cache on account change. Keychain holds secrets.
- If the network fails, preserve safe drafts and multipart state. Reauthorize on resume. Keep payment, signature and permission changes online. Persist provider requests and results with unique operation IDs. Reconcile uncertain outcomes before retrying. Add a broker only when job volume or reliability requires it.
- Isolate local Compose and test databases, staging accounts/buckets and production secrets. Use synthetic fixtures and test providers. Monitor request failures, provider retries, queue age and backup failures. Before release, restore database and private object copies into isolation, reconcile object hashes, verify access and restore local projects from independent backups. Measure against owner-approved recovery targets.

## Incremental monorepo

The existing root remains cykordmedia. These are future paths. Create each with its first real use.

```text
.github/workflows/                 lint, tests, platform smoke checks
apps/web/
  app/                             factory, config, extensions
    api/v1/                        transport and versioned errors
    blueprints/{public,portal,admin}/
    models/ repositories/ schemas/ services/ integrations/
    templates/ static/ tasks/
  migrations/ tests/ requirements.txt wsgi.py
apps/desktop/
  main.py core/ ui/{windows,dialogs,widgets,themes}/
  api_client/ workers/ services/ modules/ local_db/ sync/
  resources/ packaging/ tests/ requirements.txt
packages/api_contracts/            OpenAPI and shared examples
database/seeds/                    synthetic fixtures
infrastructure/{docker,digitalocean,cloudflare}/
tests/{integration,e2e,security}/
docs/runbooks/ scripts/
.env.example .gitignore docker-compose.yml pyproject.toml
```

Phase 01 starts with config, CI, factory, identity migrations, API contracts, storage adapter, shell, tests and setup runbook. Add public templates in 02, studio modules in 03, portal in 04, media workers in 05–06 and offline stores in 07. Keep the logical model in docs/database and executable schema history in apps/web/migrations.
