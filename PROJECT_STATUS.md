# Phase 01 · Local foundation · 2026-12-30

**Project Status and Project Plan approved.** On 2026-12-29 the owner confirmed review and approval of both documents. The release scope and backlog are the planning baseline. The owner explicitly authorized Phase 01 and approved the initial local identity and audit migration. Phase 01 remains open. The owner authorized a separate feature branch and push for GitHub Actions. No merge or deployment is authorized.

## Phase 01 evidence

| Tasks | Local results | Remaining evidence |
|---|---|---|
| F01–F03 | GitHub HEAD read succeeded. Separate Python 3.13 environments installed and passed pip check. Docker Engine 28.5.2 returned both PostgreSQL 17 containers healthy. Integration tests verified distinct clusters, names and temporary row isolation. | GitHub workflow permissions unconfirmed. |
| F04–F06 | Flask factory, configuration validation, sanitized errors, request IDs, SQLAlchemy and OpenAPI health. Development upgraded to 0001_identity. Test upgrade, downgrade and re-upgrade passed. Unique identity, role FK and audit mutation checks passed. | Reproduce from the committed branch. Public rate limits still required before exposure. |
| F07–F08 | 42 web tests passed, including the database isolation check and 15 storage probe tests. | RS256 verification and R2 signing also tested offline. Local Keycloak sign-in verified separately. Live R2 check passed on 2026-12-30 for cykord-media-phase01-test. Unsigned GET denied with R2 Authorization error, signed GET returned all 256 bytes, expired GET returned 403 and bucket verified empty after cleanup. [Bucket setup guide](docs/runbooks/R2_SETUP.md) prepared. |
| F09–F10 | 19 desktop tests passed on macOS. Live HTTPX client received 200 from local Gunicorn. Qt discovery failed on a repeat run in a hidden directory. A fresh studio-env passed repeat tests. | Local Qt sign-in, profile restoration, navigation, native Keychain cleanup and signed-out reopen verified. Reviewed the rendered overview. Windows and staging remain pending. |
| F11–F12 | Ruff and Compose validation passed. Read-only CI workflow and [local runbook](docs/runbooks/LOCAL.md) written. | Hosted CI, branch enforcement, staging access, staging recovery drill and owner acceptance pending. |

On 2026-12-30 pip-audit flagged pip 25.1.1 in both app environments. Upgraded project-local pip to 26.3.1. Both rescans reported no known vulnerabilities. The CI definition includes package audits. No hosted run has been observed.

Keycloak 26.8.4 installed locally with owner approval. The [local runbook](docs/runbooks/KEYCLOAK.md) covers the HTTPS realm, temporary admin and desktop launcher. Flask returned the expected active demo profile with a real access token and rejected ID tokens and anonymous access. Missing PKCE and incorrect redirects failed. The realm persisted across container recreation. OTP setup is required at first administrator login. User-scoped SSL trust was approved and verified. The original 20 web and 19 desktop tests passed during identity verification. Keycloak and the API were started locally. No approval for paid services, staging deployment or production changes is assumed.

The [local recovery drill](docs/runbooks/RECOVERY.md) passed on 2026-12-30. Restoring and checking a 15,941-byte synthetic archive took 32 ms in the final run. The verifier also detected an extra permission deliberately introduced after restore. This result establishes no staging recovery target. The CI workflow now includes the drill.

## Clean-copy verification · 2026-12-30

A fresh copy of the 69 candidate repository files excluded ignored credentials and existing environments. Fresh Python 3.13 installs passed pip check. A separate Compose project started healthy PostgreSQL instances on loopback ports 56542 and 56543. Development reached 0001_identity. The disposable database passed upgrade, rollback and reapplication. All 42 web and 19 offscreen macOS desktop tests passed. The recovery drill detected deliberately excessive access. A fresh Gunicorn process on 15187 returned HTTP 200 to the health probe and HTTPX desktop client.

Ruff initially scanned installed dependency code outside a Git checkout. Explicit environment exclusions fixed it. The review of the new OpenAPI contract identified three operations covering public liveness, authenticated self-read and CSRF-protected browser logout. Route parity and health and error response checks passed. See [branch workflow runs](https://github.com/cykord/cykordmedia/actions?query=branch%3Afeature%2Fphase-01-foundation) for hosted evidence.

## Repository at intake

Local main tracked origin/main at c646317 with a clean worktree. The configured origin points to GitHub. Remote access, branch protection and Actions settings were not checked. Three tracked files existed.

| File | Finding and treatment |
|---|---|
| LICENSE | GNU GPL v3 text retained. Review third-party distribution terms before packaging. |
| PROJECT_INSTRUCTIONS.md | v1.0 engineering baseline retained unchanged. Its first-month sketch starts construction in week 2. The supplied master prompt reserves weeks 1–2 for planning and requires phase approval. |
| README.md | One heading expanded into a review and setup guide. |

No application source, environment files, dependency manifests, migrations, CI, Docker configuration, tests, AGENTS.md or project virtual environment existed. Preserve the repository name and history. There is no existing runtime interface to break.

## Workstation snapshot at intake

| Check | Observed | Consequence |
|---|---|---|
| sw_vers, uname | macOS 27.3.1, arm64 | Windows execution still needs a separate runner |
| Python and stdlib | Python 3.13.5, pip 25.1.1, venv import works, SQLite 3.49.1 | Meets Python minimum. Verify wheel compatibility in isolated environments. |
| Tools | Apple Git 2.54.0, VS Code and DaVinci Resolve app bundles present | code and gh absent from PATH. Neither CLI blocks planning. App functionality untested. |
| Docker | CLI 28.5.2, Compose v2.40.3-desktop.1, desktop-linux | Initially unreachable. An authorized follow-up confirmed Docker Engine 28.5.2. Subsequent container checks are above. |
| PostgreSQL | psql, postgres, pg_config and pg_isready absent from PATH | No local server verified. Use isolated Compose PostgreSQL after approval. |
| Active Python package metadata | Flask, Jinja2, SQLAlchemy, Alembic, Flask-Migrate, psycopg/psycopg2, Pydantic, Marshmallow, Gunicorn, PySide6, HTTPX, keyring, PyInstaller, pytest, Ruff, pre-commit, Pillow and opencv-python absent | No global installs needed. Resolve only approved phase dependencies in project environments. |
| Media CLI | FFmpeg, FFprobe, ExifTool absent from PATH | Defer to media phases. |

These checks cover the active shell and interpreter. Other environments, containers and cloud accounts may differ.

## Planning baseline and remaining decisions

| When | Owner decision | Working assumption and impact |
|---|---|---|
| Approved plan | Release 1 includes public inquiry and staff retrieval. Assign a response owner before launch. | One studio, manual follow-up, no instant reservation. Multiple studios would change every ownership key. |
| Before business modules | Confirm roles, client organization sharing and resource conflicts | Invite verified contacts, grant individual project access, reserve staff exclusively. Equipment and buffers need rules. |
| Design review | Foundation backlog approved. Validate detailed ERD, API and screen assumptions against each implementation task. | F05 identity scope approved locally. |
| Before identity and staging | Which identity provider, MFA policy, test accounts, staging region, spending cap and resources are approved? | Local Keycloak trial approved. No spending authority. A real staging demonstration remains required. |
| Before public launch | Domain, brand assets, approved media rights, social links, copy, packages, prices, inquiry fields, privacy and retention periods? | Keep portfolio unpublished until cleared. Define spam controls and response owner. |
| Before bookings and billing | Timezone, staffing, holds, cancellation, taxes, currencies, deposits, refund rules, jurisdictions, contract evidence, signature and email vendors? | Staff confirmation only. No automatic charges or binding templates. Clarify calendar, accounting and print integrations. |
| Before media and release | Storage roots, volume, bandwidth, RAW archive policy, streaming needs, download expiry, recovery time and acceptable data loss? | Keep masters local with independent backups. Set measurable restore, throughput and load targets before testing. |

The automated desktop check passed with a real Keycloak exchange and native Keychain. After two earlier timeouts, the owner confirmed browser sign-in on 2026-12-30. The local API audit recorded successful Studio Demo profile reads at 00:24:30 and 00:24:31 EST, consistent with login and restoration in the second window. The interactive run’s final logout assertion was not independently observed.

Next evidence needed is administrator MFA enrollment and Windows verification for the [local Keycloak trial](docs/decisions/0002-identity-trial.md). See [Phase 01 exit evidence](PROJECT_PLAN.md#phase-01-exit-evidence).
