# Delivery plan

The 28 weeks are an estimate. Re-estimate after design review and the identity and storage trials. Each phase ends with evidence review and explicit owner approval. Launches, provisioning and production changes require separate authorization.

## Approved MVP and releases

**Release 1 · Week 7.** A visitor can browse approved photography and video work, understand packages, and submit a contact, consultation or booking inquiry on mobile or desktop. Authorized staff can retrieve the saved inquiry and manage published content. Invalid submissions create no record. A request promises no availability. Staff follow up manually. Full CRM, authenticated clients and money movement follow later.

**Release 2 · Week 15.** Staff can turn that inquiry into a scheduled project. A verified client can review a proposal, sign and pay through the portal.

**Release 3 · Week 28.** Studio staff can process local media, resume transfers, manage reviews and deliver approved files from tested Windows and macOS builds.

| Phase | Weeks | Demonstration required for exit |
|---|---|---|
| 00 Design | 1–2 | Review the artifacts and decisions below |
| 01 Foundation | 3–4 | Authenticated desktop call in isolated staging plus all foundation checks below |
| 02 Public site | 5–7 | At 360, 768 and 1440 px, navigate the sitemap, verify metadata and keyboard forms, publish approved content and retrieve one valid inquiry. Reject invalid input and unauthorized edits. |
| 03 Studio operations | 8–11 | Convert inquiry to lead, client, booking and project on desktop. Two concurrent requests for one resource yield one confirmed slot. Show calendar, tasks and milestones. |
| 04 Portal | 12–15 | Two isolated clients exercise proposal, contract, deposit, invoice, refund and notification flows in test mode. Replayed events post once. Cross-client reads fail. |
| 05 Photography | 16–19 | Import duplicates safely, batch export, interrupt and resume an upload, verify checksum and proof selections. Original hashes stay unchanged. |
| 06 Video | 20–22 | Generate proxy, attach timed revision to v1, approve v2 and retrieve only released files. Expired access fails. |
| 07 Operations | 23–25 | Restart offline queue, replay once, surface stale edits, reconcile report totals and demonstrate failed job alerts. Add Celery/Redis only for justified durable tasks. |
| 08 Release | 26–28 | Demonstrate end-to-end flow, security and agreed load thresholds, timed restore, signed installers as required, support guide, staging rollback and approved production smoke checks. |

## Phase 00 review checklist

| ID | Acceptance evidence | State |
|---|---|---|
| D1 | Inventory accounts for all three tracked files, OS, tool versions, gaps and existing work | Recorded in [status](PROJECT_STATUS.md) |
| D2 | One MVP boundary, three release outcomes, role matrix and journeys covering inquiry through delivery and exceptions | [Workflow draft](docs/workflows/BUSINESS_WORKFLOWS.md) |
| D3 | Four components, data ownership, trust boundaries, future paths, nine database schemas and versioned API proposal | [Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md), [ERD](docs/database/DATABASE_DESIGN.md), [API](docs/api/API_STANDARDS.md) drafted |
| D4 | Public sitemap, portal and desktop navigation, a wireframe per surface and responsive checks | [UI draft](docs/ui/UI_DESIGN_SYSTEM.md) |
| D5 | Every foundation item has a dependency and demonstrable result. Risks and later decisions have deadlines. | Backlog below and status register drafted |
| D6 | Owner records acceptance or revisions for D2–D5, resolves exit decisions and explicitly authorizes Phase 01 | **Approved 2026-12-29.** Owner authorized local Phase 01 and subsequently approved the first local identity and audit migration. |

## Phase 01 backlog · approved sequence

D6 passed. See [implementation evidence](PROJECT_STATUS.md#phase-01-evidence) for current progress. Keep real provider and staging checks distinct from local tests.

| ID | Depends on | Deliverable and acceptance check |
|---|---|---|
| F01 | D6 | Confirm GitHub access and workflow permissions. Verify Docker server. Define Python target, separate web/desktop dependency sets, Ruff and pytest config. Fresh environments install and import both stacks. |
| F02 | F01 | Add ignore rules before local config, safe variable-only .env.example and configuration validation. Missing production secrets stop startup without printing values. Test config rejects a shared production database. |
| F03 | F02 | Compose PostgreSQL with loopback binding, named development volume and disposable test DB. Health probe succeeds and a test fixture cannot change development rows. |
| F04 | F02 | Flask factory, WSGI entry, separate configuration profiles, structured request IDs and error handling. Two test apps keep independent config. Gunicorn smoke launch responds locally. |
| F05 | F03,F04, identity model review | Configure SQLAlchemy 2 and Alembic. Migrate only reviewed identity, access and audit essentials. Upgrade empty test DB, enforce unique subject and role FKs, roll back disposable revision and reapply. |
| F06 | F04 | Publish OpenAPI health contract and implementation. Check public 200, JSON schema, request ID and sanitized 404/405. Simulate DB loss and verify liveness is independent. |
| F07 | F05,F06, provider choice for real login | Add session/CSRF, identity mapping, role checks, audit and current-user contract. Valid test principal gets own identity. Missing/expired token gets 401, denied role gets 403, invalid CSRF fails. |
| F08 | F07 | Private object storage adapter with local fake. Test denied scope, short expiry, key isolation and redacted logs. Verify a synthetic object round trip in authorized isolated R2 before exit. |
| F09 | F01,F06 | PySide6 shell, QSS, navigation, HTTPX client and cancellable worker. Delayed health request leaves UI responsive. Timeout, offline, retry and cancellation have visible states. |
| F10 | F07,F09, approved identity setup | System browser code flow with PKCE, OS credential store and logout. Show current user, reject invalid callback state, clear credentials on logout and deny protected calls after logout. |
| F11 | F01, extend as F03–F10 land | GitHub Actions with least privileges. Run Ruff, dependency checks, pytest, isolated migrations and contract tests. Smoke desktop on macOS and Windows. Retain passing reports and prove a failing check blocks acceptance. |
| F12 | F08,F10,F11, authorized staging | Document bootstrap, secrets, migration, backup, rollback and smoke runbook. Deploy only when authorized. Demonstrate real staging login, protected read, failed unauthorized read, R2 isolation and recovery with synthetic data. |
| F13 | F11, F12 evidence and reviewed foundation SHA | Establish the [permanent GitHub strategy](docs/decisions/0003-branching-and-deployment.md). Protect main and develop, configure separate deployment environments and verify promotion, tagging and rollback without production provisioning. |

Target week 3 for F01–F06 and CI setup. Target week 4 for integration and demonstration. Request access decisions early. A delayed provider or staging approval moves the gate.

## Phase 01 exit evidence

- [ ] From a clean checkout reproduce setup, migration cycle and local startup using the runbook. Attach F01–F06 results and reviewed OpenAPI diff.
- [ ] Record passing positive and negative F07–F10 tests, including redaction and UI responsiveness. Confirm desktop configuration contains no database or privileged R2 credentials.
- [ ] Link F11 reports with zero failing required checks, review dependency findings and resolve release blockers.
- [ ] Record F12 staging demonstration with environment, revision, sanitized request IDs, rollback outcome and reviewer. Mocks alone cannot close this gate.
- [ ] Attach F13 evidence for the develop baseline, both branch rulesets, a blocked then passing PR, environment restrictions, secret isolation, staging branch transition and a non-deploying release, hotfix and rollback rehearsal.
- [ ] Update status, changelog and decision log. Obtain owner acceptance and separate approval to start Phase 02.
