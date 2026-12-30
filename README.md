# Cykord Media Business App

Cykord Media will manage a photography and video commission from first inquiry to final delivery. The public website, client portal and studio desktop will share one Flask backend.

**Phase 01 · Local foundation in progress.** Flask, PostgreSQL, Alembic and a PySide6 connection dashboard run locally. The [local Keycloak trial](docs/runbooks/KEYCLOAK.md) provides desktop sign-in. The website, portal and hosted authentication remain future work.

Start with the [local setup, run and verification commands](docs/runbooks/LOCAL.md). The [OpenAPI contract](packages/api_contracts/openapi.json) covers health, current user and browser logout. See [current test evidence](PROJECT_STATUS.md#phase-01-evidence) for limitations.

See [Recovery and storage verification](docs/runbooks/RECOVERY.md) for the local PostgreSQL restore drill and staging checklist. The [private R2 test bucket guide](docs/runbooks/R2_SETUP.md) covers setup and cleanup.

## Review path

1. Read the [assessment and open decisions](PROJECT_STATUS.md) and [release plan, acceptance criteria and foundation backlog](PROJECT_PLAN.md).
2. Walk through the [business workflows and access rules](docs/workflows/BUSINESS_WORKFLOWS.md) with the [screen sketches](docs/ui/UI_DESIGN_SYSTEM.md).
3. Review the [architecture and proposed tree](docs/architecture/SYSTEM_ARCHITECTURE.md), [decision record](docs/decisions/0001-foundation.md), [logical database model](docs/database/DATABASE_DESIGN.md) and [API conventions](docs/api/API_STANDARDS.md).

Open Markdown in a viewer with Mermaid support for diagrams. No credentials or installation are needed for review. From the repository root, these read-only checks report local prerequisites. The last command needs a running local engine.

```sh
git status --short --branch
python3 --version
git --version
docker compose version
docker version
```

Contributors should read [AGENTS.md](AGENTS.md) and [the engineering baseline](PROJECT_INSTRUCTIONS.md). See the [change history](CHANGELOG.md) and [license](LICENSE).
