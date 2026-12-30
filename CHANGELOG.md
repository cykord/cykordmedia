# Changelog

## Unreleased · 2026-12-30

- Verified the local foundation in an isolated copy. Added alternate database and smoke ports, occupied-port detection and explicit Ruff environment exclusions.

- Verified live R2 upload, private retrieval, expiry and cleanup. Fixed TLS trust for Python installations without default CA files and recognized the specific R2 missing-authorization response. All 20 focused storage and provider tests passed.

- Added a disposable PostgreSQL restore drill, excess permission check and staging recovery runbook.
- Prepared the private R2 bucket setup guide, secret-free configuration template and opt-in synthetic storage check. Verified simulated failure and cleanup cases locally.

- Confirmed local browser sign-in with the owner and verified two authenticated demo profile reads in the API audit log.

- Added automatic and interactive desktop checks for the local Keycloak realm and native credential store. Corrected the next action after rejected credentials and added retry and local sign-out for unavailable services.

- Added optional desktop OAuth authorization code flow with PKCE, native credential adapters and local sign-out. Added API token verification, private R2 download signing, offline provider tests and CI package audits.
- Installed the approved local Keycloak trial with HTTPS, administrator OTP enrollment policy, development profile mapping and live authorization-code tests. Production provider selection remains open.

## Unreleased · 2026-12-29

- Started approved Phase 01 locally with Python environments, isolated Compose PostgreSQL, Flask factory, approved 0001_identity migration, health and identity routes, OpenAPI, private storage boundary and desktop health dashboard.
- Added local verification scripts, tests, GitHub Actions definition and runbook. Live identity and storage integrations remain pending.
- Recorded owner approval of the Project Status and Project Plan. Verified Docker Engine availability on recheck.
- Added Phase 00 repository assessment, contributor guidance, release gates, foundation backlog and design proposals for architecture, data, API, workflows and UI.
- Expanded the README with review links and prerequisite checks. No runtime changes.
