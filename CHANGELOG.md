# Changelog

## Unreleased · 2026-12-31

- Store longer ASCII access tokens in one Windows Credential Manager entry. Preserve short credentials and the macOS Keychain path. The Windows staging retest passed.

- Prepared an isolated Keycloak staging build, realm checks and repeatable PostgreSQL TLS and desktop authorization rehearsal in the develop worktree.

- Prepared the local Flask staging package with pinned wheels, an allowlisted image context, staging-only connection limits and synthetic binding tests. No hosted changes.

- Prepared the Phase 01 candidate refresh with recovery tests and the updated staging login checks. Retained isolated profile trials and private deployment settings.

- Recorded the Phase 01 candidate gaps before creating develop.

- Adopted main as the sole production branch and develop for staging. Added F13 to Phase 01 for implementation and verification of the permanent GitHub standard.

- Closed both incomplete recovery attempts. Replaced the CA file inequality check with verified server names and distinct server public keys before copy login.

- Retired the expired 1231 launcher. Pinned the 1231b attempt to its own directory and repeated source checks before sign-in.

- Preserved the signed Keycloak session identifier during recovery and added credential-free sign-in diagnostics.
- Guarded the 1231 marker pair against concurrent launches and stale receipts.
- Added a single-run managed restore launcher, Docker isolation checks and an interactive PKCE helper. Expanded session verification to cover both recovered accounts and every client.

- Added a read-only managed recovery preflight for the approved staging drill. It checks the database role boundaries and matches the synthetic profile to the Keycloak subject before any markers are written.

- Rehearsed PostgreSQL and Keycloak recovery through an audited Flask profile read with synthetic identities and no external networking. Added target and receipt isolation checks.

- Prepared the [service recovery rehearsal](docs/runbooks/SERVICE_RECOVERY.md) with a cost estimate, isolation gates, timing criteria and cleanup record. No resources were created.

- Verified local administrator MFA with the owner and added an isolated Keycloak trial covering PKCE, role checks, disablement, refresh denial, signing-key overlap, expiry and recovery. Documented the outstanding-token risk.

- Published [Phase 01 candidate 86aa581](https://github.com/cykord/cykordmedia/actions/runs/52877010098) with isolated PostgreSQL mapping tests and private target checks. Web, macOS and Windows CI passed.

- Deployed Flask 501b53a to staging. Verified a 429 on profile request 61, Retry-After, health availability, recovery and authenticated profile access.
- Verified separate cellular and workstation quotas. On [PR #1](https://github.com/cykord/cykordmedia/pull/1), observed a disabled merge button with a required web failure, removed the test and verified six successful checks and an enabled merge button. The PR remains open.
- Protected main with pull requests, strict GitHub Actions checks and blocks on force pushes and deletion.
- Added bounded per-IP request limits for API v1 with separate route budgets, HTTP 429, Retry-After, OpenAPI 1.1.0 and regression tests.

- Added the [Phase 01 acceptance assessment](docs/PHASE_01_REVIEW.md) and regression coverage for disabled identities and refreshed signing key sets.

- Prepared the Windows staging launcher and an eight-file source archive with packaging tests. Interactive Windows verification remains pending.
- Rehearsed staging API maintenance and reopening on the initial release. Added a hosted profile smoke check using browser PKCE without a database login.
- Verified the staging point-in-time restore across both databases and removed the temporary copy. Full service recovery against restored data remains open.
- Added staging recovery markers, read-only verification of a separate restore target and duplicate-run safeguards.
- Verified the live R2 staging round trip, signed URL expiry and empty private bucket. Revoked both temporary staging tokens.
- Added an isolated staging R2 probe with separate signing and upload credentials, authorization denials and bucket emptiness checks.
- Added a staging desktop launcher and verified macOS Keychain restoration and sign-out across independent PySide6 processes.
- Confirmed that the hosted staging profile rejected anonymous and ID-token requests and returned the mapped Studio Demo profile with a matching audit event.
- Added the single-account staging mapping, authenticated profile and audit verification with PostgreSQL regression tests.
- Verified the live staging API and private PostgreSQL connection. Fixed structured VPC address handling in both deployment monitors.
- Published the isolated Flask staging runtime and added a price-limited deployment launcher with private PostgreSQL binding and duplicate checks.
- Recorded the live operator handoff and added a staging browser check using the desktop PKCE flow and local API token validator.
- Added the staging operator handoff with OTP checks, management-role verification and temporary master account disablement.
- Fixed hidden password input on detached staging consoles and added terminal regression checks.
- Added a private staging console helper for initial operator and synthetic login setup, with mandatory operator OTP enrollment and no staging role grants.
- Corrected the deployment token instructions for explicit staging project assignment and added a creation-specific 403 diagnostic.
- Removed the custom-domain-only edge cache flag from the Keycloak starter-domain spec and added regression coverage.
- Added non-billable Keycloak app validation using placeholder credentials, a $25 monthly quote limit and sanitized creation errors.
- Added sanitized inventory diagnostics and duplicate prevention checks for omitted App Platform listings.
- Fixed public HTTPS trust for the Keycloak deployment launcher on Python installations without default roots. Database certificate verification remains separate.

- Prepared a separate staging Keycloak build and deployment command. Verified production-mode startup with disposable PostgreSQL 17 over TLS. Verified the published deployment branch at 6c80cb5. DigitalOcean accepted app creation and built the reviewed commit. First deployment failed with connection refused on port 8080. The subsequent deployment reached ACTIVE. Verified staging discovery, signing keys, login form, PKCE and redirect restrictions, and blocked management routes.

- Added the approved one-time staging identity runner with pinned revision, verified TLS, temporary migration privileges and offline safeguards. The owner reported a successful staging commit of 0001_identity and verified cleanup and runtime access.

- Reviewed the staging schema baseline and rehearsed migration SQL and restricted API grants in disposable PostgreSQL 17. No live schema changes.

- Recorded three verified staging TLS logins and all nine corrected CONNECT results. Tested read-only schema queries locally as each service role.

- Recorded the approved DigitalOcean database configuration and single trusted source. Added the quote and migration review checklist.

- Recorded the successful hosted rerun and prepared the [DigitalOcean staging plan and cost estimate](docs/runbooks/DIGITALOCEAN_STAGING.md) for review.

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
