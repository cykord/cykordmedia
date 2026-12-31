# PROJECT_INSTRUCTIONS.md

# Photography & Videography Business Platform

**Document type:** Project instructions and engineering standards  
**Version:** 1.1\
**Updated:** 2026-12-31\
**Status:** Working baseline — validate assumptions before implementation

## 1. Project mission

Build an integrated photography and videography business platform consisting of:

1. A responsive public website for portfolio, services, inquiries, and booking requests.
2. A secure client portal for project status, proposals, contracts, payments, galleries, proofing, and delivery.
3. A cross-platform Python desktop application for studio operations, photography/video workflows, local media processing, and bulk uploads.
4. A centrally hosted Flask API and PostgreSQL database connecting all interfaces.

**Primary rule:** Build one coherent system with a shared backend and business rules. Do not create separate databases or independent business logic for the website and desktop app.

## 2. Approved stack

| Area | Standard |
| --- | --- |
| Backend | Python 3.12+ and Flask |
| Website UI | HTML5, CSS3, jQuery, Jinja2; Bootstrap optional |
| Desktop UI | PySide6 / Qt Widgets; QSS for styling |
| API | Versioned REST JSON API, `/api/v1` |
| Cloud database | DigitalOcean Managed PostgreSQL |
| ORM and migrations | SQLAlchemy 2.x and Alembic / Flask-Migrate |
| Desktop offline cache | SQLite |
| Cloud application | DigitalOcean App Platform |
| Object storage | Cloudflare R2 (S3-compatible) |
| Background tasks | Celery + managed Redis-compatible broker, introduced when justified |
| Payments | Stripe via backend |
| Electronic signatures | Reputable e-signature provider; legal requirements reviewed |
| Image utilities | Pillow, ExifTool; optional rawpy/OpenCV |
| Video utilities | FFmpeg / ffprobe; supported DaVinci Resolve integrations only |
| Development | VS Code, GitHub, Docker, pytest, Ruff |
| Packaging | PyInstaller; separate signed Windows/macOS builds |

Do not replace these technologies without documenting a proposed architecture decision and receiving approval.

## 3. Cloud versus local ownership

### Cloud — authoritative and always available

- Flask website, client portal, and API.
- PostgreSQL business records: users, clients, inquiries, bookings, projects, tasks, contracts, invoices, payments, galleries, and audit events.
- Authentication, role-based access, and server-side authorization.
- Stripe payment integrations and verified webhooks.
- Signed contracts and controlled document storage.
- Cloudflare R2 for optimized portfolio media, private proofs, approved deliverables, and authorized downloads.
- Transactional emails, notifications, and scheduled jobs.
- Operational logs, monitoring, backups, and restore procedures.

### Local — production and high-performance media operations

- PySide6 desktop UI for CRM, bookings, projects, media, billing, and reporting.
- Original RAW photographs, original video footage, editing projects, proxies, and high-resolution exports.
- Batch file imports, metadata extraction, renaming, thumbnails, watermarks, image conversion, video transcoding, and local upload queue.
- SQLite cache for explicitly supported offline operations.
- Local SSD/NAS working storage and independent backups.

**Security rule:** Desktop clients must call the Flask API; they must never connect directly to production PostgreSQL. Media uploads use short-lived, authorized transfers to object storage. Do not embed cloud storage master keys in the desktop app.

## 4. Architecture principles

1. **Modular monolith first.** Organize Flask into business domains; do not introduce microservices prematurely.
2. **API-first shared behavior.** Website, portal, and desktop use common services and authorization rules.
3. **Cloud source of truth.** PostgreSQL is authoritative for business and financial records.
4. **Local-first media processing.** Process large RAW and video files on workstations where practical.
5. **Separate metadata from files.** PostgreSQL stores object references and metadata; R2/local storage holds file bytes.
6. **No blocking desktop UI.** Run long tasks in Qt background workers; send progress/errors via signals.
7. **Asynchronous jobs when needed.** Start simple; introduce Redis/Celery for reliable cloud tasks, not as an initial requirement.
8. **Security by design.** Validate access on every server request, not just in the UI.
9. **Incremental releases.** Every phase must produce a demonstrable, tested capability.
10. **Backward-compatible changes.** Version APIs and perform safe database migrations.

## 5. Repository structure

```text
photography-platform/
├── apps/
│   ├── web/
│   │   ├── app/
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   ├── extensions.py
│   │   │   ├── api/v1/
│   │   │   ├── blueprints/{public,portal,admin}/
│   │   │   ├── models/
│   │   │   ├── repositories/
│   │   │   ├── schemas/
│   │   │   ├── services/
│   │   │   ├── tasks/
│   │   │   ├── templates/
│   │   │   └── static/{css,js,img}/
│   │   ├── migrations/
│   │   ├── tests/
│   │   ├── requirements.txt
│   │   └── wsgi.py
│   └── desktop/
│       ├── main.py
│       ├── core/
│       ├── ui/{windows,dialogs,widgets}/
│       ├── modules/{dashboard,crm,bookings,projects,media,contracts,billing,reports}/
│       ├── api_client/
│       ├── services/
│       ├── workers/
│       ├── sync/
│       ├── local_db/
│       ├── resources/
│       ├── packaging/
│       ├── tests/
│       └── requirements.txt
├── packages/api_contracts/
├── database/{seed,documentation}/
├── infrastructure/{docker,digitalocean,cloudflare,github_actions}/
├── tests/{integration,e2e,security}/
├── docs/{architecture,api,runbooks,decisions}/
├── scripts/
├── .env.example
├── .gitignore
├── pyproject.toml
├── PROJECT_INSTRUCTIONS.md
└── README.md
```

Prefer explicit module boundaries, dependency injection where helpful, and reusable services. Do not place API calls, SQL, or heavy file operations inside PySide6 widget event handlers.

## 6. Database standards

Use PostgreSQL schemas to separate concerns:

- `identity`: users, roles, user_roles, sessions.
- `crm`: clients, contacts, inquiries, communications.
- `booking`: services, packages, reservations, availability.
- `production`: projects, tasks, assignments, schedules.
- `documents`: proposals, templates, contracts, signatures.
- `billing`: invoices, invoice_lines, payments, refunds.
- `media`: assets, galleries, gallery_assets, selections, review_comments, deliveries.
- `content`: pages, posts, testimonials, portfolio collections.
- `system`: audit_events, notifications, job_runs, sync_changes.

### Database conventions

- Use `snake_case` identifiers and plural table names consistently.
- Prefer UUID primary keys and explicit foreign keys.
- Store times as timezone-aware UTC `timestamptz` and display in the user's timezone.
- Use `numeric(12,2)` or suitable precision for money, with an ISO currency code; never use floating-point currency.
- Add `created_at`, `updated_at`, and appropriate indexes to operational tables.
- Use controlled status values and database constraints for important invariants.
- Use Alembic migrations for all schema changes; never rely on `create_all()` to evolve production schemas.
- Use optimistic concurrency (`row_version` or equivalent) for records editable from multiple devices.
- Protect invoice issuance, payments, signatures, and audit history from unauthorized mutation.
- Keep payment-provider event IDs and idempotency keys to prevent duplicate processing.
- Keep storage keys private; generate authorized expiring URLs when needed.

## 7. API standards

- Base path: `/api/v1`.
- Domains: `/auth`, `/clients`, `/inquiries`, `/services`, `/bookings`, `/projects`, `/contracts`, `/invoices`, `/payments`, `/media`, `/galleries`, `/sync`, `/reports`.
- Use JSON for business operations; use direct-to-object-storage uploads for large media.
- Use request/response validation and consistent error envelopes.
- Paginate collection endpoints and support appropriate filtering/sorting.
- Authenticate browser sessions with secure cookies and CSRF protection.
- For desktop, use OAuth 2.0 / OIDC authorization code with PKCE through the system browser, storing credentials in OS keychain.
- Enforce resource-level authorization for each client, project, invoice, contract, gallery, and asset.
- Document APIs using OpenAPI and add contract tests.
- Do not expose internal exceptions, secrets, or database connection strings in API responses.

## 8. Desktop engineering standards

- Use PySide6 Qt Widgets and Qt Style Sheets; CSS/jQuery are for the web application, not native Qt widgets.
- Keep UI, view-model/controller, services, API client, SQLite persistence, and background workers separate.
- Use `QThreadPool` / `QRunnable` or other safe Qt worker patterns for long-running tasks.
- Never block the UI thread during uploads, media conversion, database sync, or network requests.
- Store local settings in platform-appropriate user directories; use OS keychain for secrets.
- Use a durable SQLite outbox for offline changes and a separate durable media transfer queue.
- Sync only authorized business data; never mirror the full cloud database to the desktop.
- Detect version conflicts and provide a review UI when changes cannot be safely merged.
- Treat billing, payment, signature, and access-control state as server-authoritative.
- Build and test Windows and macOS packages separately; plan code signing and notarization.

## 9. Media workflow standards

### Import and processing

1. Create or select a project.
2. Import files from approved local locations.
3. Preserve originals; do not silently overwrite or delete source files.
4. Extract metadata, compute SHA-256 where appropriate, and identify duplicates.
5. Generate thumbnails/previews and track processing status.
6. Support explicit export presets and batch operations.
7. Use FFmpeg for video transcoding and proxy generation.
8. Keep editing in professional tools such as DaVinci Resolve; integrate only through supported interfaces.

### Cloud delivery

1. Request upload authorization from Flask.
2. Transfer approved outputs directly to R2 using short-lived credentials or signed upload operations.
3. Support multipart/resumable uploads, retries, checksums, and cancellation.
4. Finalize the upload through the Flask API.
5. Save asset metadata and processing state in PostgreSQL.
6. Publish only approved assets to client galleries.
7. Use authenticated gallery access and expiring download links.

Do not assume R2 alone provides adaptive video streaming. Evaluate a dedicated streaming service for client video review if needed.

## 10. Background processing and Redis

Do not provision Redis/Celery in the initial phase unless a validated requirement demands it. Introduce it for durable asynchronous cloud workflows such as:

- Email and booking reminders.
- Contract/invoice PDF generation and delivery.
- Post-upload asset verification and gallery preview jobs.
- Webhook follow-up processing and integration tasks.
- Scheduled reports and operational notifications.

Redis is a broker/cache, **not** the authoritative business database. Persist critical job outcomes and business state in PostgreSQL. Use idempotent tasks, retry limits, dead-letter/recovery procedures, and monitoring.

## 11. Security, privacy, and reliability

- Require HTTPS and protect credentials with managed secrets/environment configuration.
- Apply least privilege, MFA for administrative users, and server-side role/resource checks.
- Never commit `.env`, API keys, passwords, private media, or customer records.
- Validate uploads by size, type, authorization, and malware scanning policy.
- Keep private R2 buckets private; do not use permanent public links for client originals.
- Use Stripe-hosted collection; never store raw card details.
- Use a compliant e-signature provider or legally reviewed process with audit evidence.
- Record meaningful audit events for sensitive operations.
- Define data retention/deletion policies, backup schedules, recovery objectives, and tested restores.
- Configure structured logs, error tracking, alerts, and health checks.
- Protect against CSRF, XSS, SQL injection, insecure direct object references, and abusive requests.
- Apply dependency scanning and review third-party licenses, especially media codecs.

## 12. Testing and quality gates

Minimum tests:

- Unit tests for business rules and data validation.
- Flask API integration tests with isolated PostgreSQL test database.
- Permission tests proving users cannot access another client's resources.
- Payment webhook idempotency and replay tests.
- Migration tests and database rollback/recovery plans.
- Desktop UI smoke tests on Windows and macOS.
- Offline sync conflict and recovery tests.
- Interrupted large-file upload and checksum tests.
- Gallery download authorization and expiration tests.
- Backup restore drills and operational smoke tests.

**Definition of done:** Code is reviewed, tested, documented, migrated, deployed to staging, and demonstrated against acceptance criteria. No phase is complete solely because a UI screen renders.

## 13. Project phases and release plan

**Baseline estimate:** 28 weeks for one experienced developer with AI assistance and occasional design/QA support. Re-estimate after Phase 0 discovery and technical spikes.

| Phase | Weeks | Focus | Exit criterion |
| --- | --- | --- | --- |
| 00 | 1–2 | Requirements, workflows, wireframes, architecture, backlog | MVP scope approved |
| 01 | 3–4 | Repository, Flask API, managed PostgreSQL, R2, desktop shell, CI | Authenticated desktop-to-API call works in staging |
| 02 | 5–7 | Public website, services, portfolio, inquiries, SEO | Public website launch-ready |
| 03 | 8–11 | CRM, bookings, projects, scheduling, desktop integration | Inquiry converts into booked project |
| 04 | 12–15 | Client portal, proposals, contracts, invoices, Stripe | Client can sign and pay |
| 05 | 16–19 | Photo import, processing, upload queue, proofing | Interrupted upload resumes and gallery works |
| 06 | 20–22 | Video proxies, versions, review, delivery | Client can review and approve video |
| 07 | 23–25 | Offline sync, automation, analytics, monitoring | Retry/conflict/recovery tests pass |
| 08 | 26–28 | Security, QA, installers, production rollout | Production acceptance approved |

### Release milestones

- **Release 1 — Week 7:** Public website, inquiries, basic foundation.
- **Release 2 — Week 15:** CRM, booking, client portal, contracts, invoices, and payments.
- **Release 3 — Week 28:** Complete studio production, media delivery, reporting, and cross-platform desktop application.

## 14. First 30-day execution plan

### Week 1
- Confirm MVP scope, client journeys, and required roles.
- Approve initial database ERD, API boundary, and repository structure.
- Create GitHub repository, backlog, and architecture decision log.

### Week 2
- Set up Python environments, Flask app factory, PySide6 shell, and local PostgreSQL.
- Create initial Alembic migrations and OpenAPI skeleton.
- Configure local development and test automation.

### Week 3
- Provision DigitalOcean staging app and Managed PostgreSQL.
- Configure private R2 test storage and environment secrets.
- Implement identity/authentication foundation and desktop API client.

### Week 4
- Implement reusable public-site templates and desktop navigation.
- Prove end-to-end inquiry creation and desktop retrieval.
- Run staging smoke tests and document setup/recovery procedures.

## 15. AI coding assistant operating instructions

When generating or changing code for this project:

1. **Read this file first.** Treat it as the baseline for architecture and technology decisions.
2. State the phase, feature, files to change, dependencies, and acceptance criteria before substantial edits.
3. Inspect existing files before changing them. Preserve established conventions and working features.
4. Produce complete runnable implementations rather than pseudocode when asked to build a feature.
5. Keep changes scoped to the requested module. Do not silently rewrite unrelated components.
6. Provide database migrations for schema changes and API contract updates for endpoint changes.
7. Add or update automated tests for changed behavior, especially permissions and financial operations.
8. Do not fabricate credentials, deployment results, test outcomes, or completed integrations.
9. For unavailable external services, use clearly labeled development adapters or mocks.
10. Explain setup commands, environment variables, and verification steps for each deliverable.
11. Use secure defaults; do not disable TLS verification or hardcode credentials to work around errors.
12. Before declaring completion, report what was implemented, what was actually tested, known limitations, and the next task.
13. Do not start the next project phase without approval after its exit criteria are met.
14. Update `docs/decisions/` when changing core architecture and update this instruction file only with approval.

## 16. Open decisions to confirm

- Business/studio name, domain, branding, and design system.
- Exact service packages, pricing, taxes, and deposit policies.
- Identity provider and client login experience.
- Electronic signature provider and required jurisdictions.
- Preferred transactional email provider.
- Video streaming/review service versus self-hosted review renditions.
- Whether full RAW/video masters require offsite cloud archival.
- Studio staffing, permission roles, and equipment booking rules.
- Required integrations with calendars, editing tools, accounting, or print labs.
- Target storage volume, upload bandwidth, budget, and recovery objectives.

Until decided, implement configurable interfaces and document assumptions rather than embedding permanent choices.

## 17. Success criteria

The platform succeeds when a prospective client can inquire and book online; studio staff can manage the resulting project from the desktop; the client can review a proposal, sign, and pay securely; local media can be processed and uploaded reliably; the client can proof and download approved work; and business data remains consistent across web, cloud, and desktop interfaces.

## 18. Permanent GitHub branching and deployment standard

Use `main` as the sole production branch and `develop` for integration and staging. Branch `feature/*` from and back into `develop`. Cut `release/*` from tested `develop` and `hotfix/*` from `main`. Promote both through pull requests to `main` and synchronize fixes back through pull requests.

Protect both long-lived branches against direct pushes, force pushes and deletion. Require current pull requests and all three foundation CI jobs. Separate staging and production credentials and approvals. Require explicit owner release approval and separate production deployment approval. Follow [ADR 0003](docs/decisions/0003-branching-and-deployment.md) for version tags, rollback and exceptions during transition. All Git and deployment authorization requirements continue to apply.
