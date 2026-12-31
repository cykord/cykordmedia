# Phase 01 · Local foundation · 2026-12-30

**Project Status and Project Plan approved.** On 2026-12-29 the owner confirmed review and approval of both documents. The release scope and backlog are the planning baseline. The owner explicitly authorized Phase 01 and approved the initial local identity and audit migration. Phase 01 remains open. The owner authorized a separate feature branch and push for GitHub Actions. Separate staging approvals are recorded below. No merge or production deployment is authorized.

## Security and acceptance assessment

**Open as of 2026-12-30.** The [review and evidence checklist](docs/PHASE_01_REVIEW.md) records 143 passing web tests and 24 passing macOS desktop tests. The staging API enforces [rate limits](#phase-01-request-limits). GitHub requires [three checks on main](#main-branch-protection). Windows interaction, live provider tests, end-to-end recovery and owner acceptance remain open. No phase transition was made.

## Phase 01 evidence

| Tasks | Local results | Remaining evidence |
|---|---|---|
| F01–F03 | GitHub HEAD read succeeded. Separate Python 3.13 environments installed and passed pip check. Docker Engine 28.5.2 returned both PostgreSQL 17 containers healthy. Integration tests verified distinct clusters, names and temporary row isolation. | Branch publication and workflow execution verified. |
| F04–F06 | Flask factory, configuration validation, sanitized errors, request IDs, SQLAlchemy and OpenAPI health. Development upgraded to 0001_identity. Test upgrade, downgrade and re-upgrade passed. Unique identity, role FK and audit mutation checks passed. | Committed checkout verified. Local API limits passed. Hosted verification remains pending. |
| F07–F08 | 42 web tests passed, including the database isolation check and 15 storage probe tests. | RS256 verification and R2 signing also tested offline. Local Keycloak sign-in verified separately. Live R2 check passed on 2026-12-30 for cykord-media-phase01-test. Unsigned GET denied with R2 Authorization error, signed GET returned all 256 bytes, expired GET returned 403 and bucket verified empty after cleanup. [Bucket setup guide](docs/runbooks/R2_SETUP.md) prepared. |
| F09–F10 | 19 desktop tests passed on macOS. Live HTTPX client received 200 from local Gunicorn. Qt discovery failed on a repeat run in a hidden directory. A fresh studio-env passed repeat tests. | Local Qt sign-in, profile restoration, navigation, native Keychain cleanup and signed-out reopen verified. Reviewed the rendered overview. Windows offscreen tests passed. macOS staging sign-in and restoration passed. Interactive Windows verification remains pending. |
| F11–F12 | Ruff and Compose validation passed. Read-only CI workflow and [local runbook](docs/runbooks/LOCAL.md) written. | All three hosted jobs passed on attempt 3. Main now requires passing checks and a pull request. Staging database bootstrap passed. The [hosted profile and audit check](#synthetic-profile-mapping) passed. The macOS staging session passed. The [private staging R2 probe](#private-staging-r2) passed. Isolated database recovery passed. The [first-deployment access drill](#first-deployment-api-recovery) restored API access. Recovery against restored data and owner acceptance remain pending. |

On 2026-12-30 pip-audit flagged pip 25.1.1 in both app environments. Upgraded project-local pip to 26.3.1. Both rescans reported no known vulnerabilities. The CI definition includes package audits. The hosted web and Windows jobs passed their dependency audits.

Keycloak 26.8.4 installed locally with owner approval. The [local runbook](docs/runbooks/KEYCLOAK.md) covers the HTTPS realm, temporary admin and desktop launcher. Flask returned the expected active demo profile with a real access token and rejected ID tokens and anonymous access. Missing PKCE and incorrect redirects failed. The realm persisted across container recreation. OTP setup is required at first administrator login. User-scoped SSL trust was approved and verified. The original 20 web and 19 desktop tests passed during identity verification. Keycloak and the API were started locally. No approval for paid services, staging deployment or production changes is assumed.

The [local recovery drill](docs/runbooks/RECOVERY.md) passed on 2026-12-30. Restoring and checking a 15,941-byte synthetic archive took 32 ms in the final run. The verifier also detected an extra permission deliberately introduced after restore. This result establishes no staging recovery target. The CI workflow now includes the drill.

## Clean-copy verification · 2026-12-30

A fresh copy of the 69 candidate repository files excluded ignored credentials and existing environments. Fresh Python 3.13 installs passed pip check. A separate Compose project started healthy PostgreSQL instances on loopback ports 56542 and 56543. Development reached 0001_identity. The disposable database passed upgrade, rollback and reapplication. All 42 web and 19 offscreen macOS desktop tests passed. The recovery drill detected deliberately excessive access. A fresh Gunicorn process on 15187 returned HTTP 200 to the health probe and HTTPX desktop client.

Ruff initially scanned installed dependency code outside a Git checkout. Explicit environment exclusions fixed it. The review of the new OpenAPI contract identified three operations covering public liveness, authenticated self-read and CSRF-protected browser logout. Route parity and health and error response checks passed. See [branch workflow runs](https://github.com/cykord/cykordmedia/actions?query=branch%3Afeature%2Fphase-01-foundation) for hosted evidence.

## Published branch · 2026-12-30

Published [16af8a8](https://github.com/cykord/cykordmedia/commit/16af8a88b3293e94f5228431bf7f524f5645a050) on feature/phase-01-foundation without merging. The remote main branch remained at c646317. A fresh checkout of the commit passed 42 web and 19 desktop tests, the migration cycle, database recovery and the Gunicorn to HTTPX smoke test. Local JUnit reports are under `.local/verification/16af8a8/` and excluded from Git.

[Foundation attempt 3](https://github.com/cykord/cykordmedia/actions/runs/52691202879/attempts/3) passed on web, Windows and [macOS](https://github.com/cykord/cykordmedia/actions/runs/52691202879/job/163090579216) with all three reports available. Branch protection was subsequently enabled. See the [PR drill](#main-branch-protection) for subsequent evidence.

The [DigitalOcean staging proposal](docs/runbooks/DIGITALOCEAN_STAGING.md) estimates $12.63 for seven days including a restore drill, or $50.15 monthly before tax and extras. The owner confirmed account setup, project creation and spend alerts on 2026-12-30. The owner approved one $15.15/month database. The supplied setup screenshot shows PostgreSQL 17 Standard, one primary, 1 vCPU, 1 GB RAM, 10 GiB and default-nyc1. The latest Network Access screenshot shows a green cluster indicator and one temporary IPv4 /32 trusted source. The Users & Databases screenshot confirms cykord_staging and keycloak_staging plus cykord_app, cykord_migrator and keycloak_app. The owner reported three verified PostgreSQL 17 TLS logins and nine correct effective CONNECT results (three allowed, six denied). All three logins have TEMP and public USAGE, no database or public CREATE, and zero writable schemas, target schemas and public relations in the inspected categories. A local PostgreSQL 17 rehearsal of revision 0001_identity SQL passed runtime queries and nine denial checks. The owner approved 0001_identity only for cykord_staging. The [staging runner](docs/runbooks/DIGITALOCEAN_STAGING.md#approved-identity-bootstrap) passed a local PostgreSQL 17 TLS rehearsal, forced rollback and grant cleanup, repeat rejection, TLS negative tests and nine denial checks. Ten offline safeguards passed. On 2026-12-30 the owner supplied the live Cykord staging runner output. The runner verified temporary CREATE removal before commit and confirmed revision 0001_identity, ownership, the audit trigger and runtime access after commit. The general Alembic guard is unchanged. The owner also approved one $25/month staging Keycloak app and a separate build-only Git branch. Other deployments require separate approval. Staging recovery remains pending.

The [Keycloak deployment](docs/runbooks/DIGITALOCEAN_STAGING.md#keycloak-deployment) passed local image startup, PostgreSQL TLS, readiness and discovery checks. The owner published deploy/keycloak-staging. Anonymous Git access and the launcher both verified the [reviewed three-file commit](https://github.com/cykord/cykordmedia/commit/6c80cb57f524e75b476e83d203922217e57126f8). The DigitalOcean connection returned the expected default NYC1 VPC and an empty App Platform inventory before launch. After an initial URL error, a credential-free check reproduced the missing Python trust roots. The launcher now uses the existing public CA bundle. A live anonymous request reached the expected HTTP 401, all six launcher tests passed, and the prompt was reopened. A later KeyError did not identify the missing field. DigitalOcean still reported no apps. Added inventory validation and a project resource cross-check. All 18 launcher tests passed. The owner reported Keycloak schema readiness followed by HTTP 400 during app creation. The DigitalOcean app list remained empty. Added proposal validation and cost checks. The live proposal rejected disable_edge_cache on the starter domain. Removed that option and verified all 27 launcher tests. DigitalOcean reported no apps before retry. The corrected proposal passed and the schema was ready. Creation returned HTTP 403. App inventory was empty. Prior token guidance omitted project:assign_resource and project:update required for explicit project placement. The owner reported creation accepted after retry. DigitalOcean confirmed one NYC 2 GiB Keycloak instance configured on the expected NYC1 VPC and a successful build of 6c80cb5. The first deployment failed after 33 readiness attempts. The provider reported TCP connection refused on port 8080. The configured service port and discovery probe match. The subsequent deployment reached ACTIVE on the same reviewed commit. The effective database trusted source was not independently inspected.

### Staging Keycloak verification · 2026-12-30

The [staging issuer discovery document](https://cykord-staging-auth-phfya.ondigitalocean.app/realms/cykord-staging/.well-known/openid-configuration) and signing keys returned HTTPS 200. Issuer and endpoints matched, with one RS256 signing key. The desktop client reached an uncached login form using S256 and a dynamic loopback port. Missing PKCE returned invalid_request and an incorrect callback returned 400. Admin, master discovery, readiness and metrics returned public 404 responses. No credentials were submitted. Staging MFA, a synthetic login, token exchange and the authenticated API demonstration remain open.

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
| Before identity and staging | Which identity provider, MFA policy, test accounts, staging region, spending cap and resources are approved? | The $15.15/month database, $25/month Keycloak and $10/month Flask staging services are approved. A real staging demonstration remains required. |
| Before public launch | Domain, brand assets, approved media rights, social links, copy, packages, prices, inquiry fields, privacy and retention periods? | Keep portfolio unpublished until cleared. Define spam controls and response owner. |
| Before bookings and billing | Timezone, staffing, holds, cancellation, taxes, currencies, deposits, refund rules, jurisdictions, contract evidence, signature and email vendors? | Staff confirmation only. No automatic charges or binding templates. Clarify calendar, accounting and print integrations. |
| Before media and release | Storage roots, volume, bandwidth, RAW archive policy, streaming needs, download expiry, recovery time and acceptable data loss? | Keep masters local with independent backups. Set measurable restore, throughput and load targets before testing. |

The automated desktop check passed with a real Keycloak exchange and native Keychain. After two earlier timeouts, the owner confirmed browser sign-in on 2026-12-30. The local API audit recorded successful Studio Demo profile reads at 00:24:30 and 00:24:31 EST, consistent with login and restoration in the second window. The interactive run’s final logout assertion was not independently observed.

Next evidence needed is administrator MFA enrollment and interactive Windows verification for the [local Keycloak trial](docs/decisions/0002-identity-trial.md). See [Phase 01 exit evidence](PROJECT_PLAN.md#phase-01-exit-evidence).

The staging owner selected user management only after MFA. The [first-user helper](docs/runbooks/DIGITALOCEAN_STAGING.md#first-staging-users) is local. The public staging account page returned HTTP 200. The owner approved temporary bootstrap and retirement after MFA verification. The isolated Keycloak rehearsal confirmed required actions and duplicate rejection. DigitalOcean showed Healthy and a connected Bash console. The owner subsequently confirmed the live handoff below.

The first live console attempt stopped before bootstrap form submission on a /dev/tty error. Revised input passed a detached terminal test, noninteractive rejection and an isolated three-password Keycloak 26.8.4 rehearsal without echo. All 32 console and deployment tests passed. The owner supplied the successful retry output and confirmed a new staging-operator sign-in with MFA on 2026-12-30.

The [operator handoff](docs/runbooks/DIGITALOCEAN_STAGING.md#operator-handoff) passed an isolated Keycloak 26.8.4 rehearsal. Missing OTP blocked the grant and the role list stayed empty. After enrollment, the operator could read the synthetic user. Master user and staging client listings returned 403. Disabling the bootstrap account invalidated the previous admin session (401). The owner supplied live output confirming private operator access, denied master and client listings, accepted bootstrap disablement and rejection of its previous session.

The [staging browser sign-in](docs/runbooks/DIGITALOCEAN_STAGING.md#staging-browser-sign-in-check) passed on macOS on 2026-12-30. The real staging issuer returned an authorization code for studio-demo. The desktop PKCE exchange and local web validator confirmed the API token, desktop client, synthetic username and UUID subject. The validator rejected the ID token. All 36 focused tests passed. No identity mapping, hosted Flask call, native credential storage or logout was performed by this check.

### Staging Flask API

The owner approved the additional fixed $10/month instance and isolated deployment branch on 2026-12-30. GitHub HEAD matched [cf141a5](https://github.com/cykord/cykordmedia/commit/cf141a52e1c42bc2b0de148371c44a2fa171b43f). The Linux amd64 build, dependency checks, Gunicorn health 200, anonymous profile 401, no-store, request IDs, pool limit, verify-full settings and invalid binding rejection passed in isolation. The connector received HTTP 403 for database update permission. Only Keycloak was listed after the attempt. The [private launcher](docs/runbooks/DIGITALOCEAN_STAGING.md#flask-staging-deployment) passed focused checks and opened for owner credential entry. The owner reported successful database preflight and creation, followed by a local monitor AttributeError. DigitalOcean confirmed one ACTIVE API on cf141a5, fixed 1 GiB, on 2026-12-30 at 20:18:27 UTC. The [live health check](https://cykord-staging-api-8xxux.ondigitalocean.app/api/v1/health) returned 200 (24e45b2f-4730-4927-9d09-0f2931aac453). Anonymous profile returned 401 (da98c7f2-165b-4438-9897-93b9a2b0773f). Both returned no-store. The approved private API /32 was added while preserving the workstation and Keycloak sources. The running API confirmed verified TLS, cykord_app on cykord_staging and identity.users access. Both launchers now handle structured VPC addresses. Ruff and 70 focused tests passed. The subsequent synthetic profile check passed.

### Synthetic profile mapping

The owner approved the [studio-demo mapping](docs/runbooks/DIGITALOCEAN_STAGING.md#synthetic-staging-profile) limited to users.read_self. The staging launcher opened for private credential entry. Anonymous HTTPS denial returned 401 before setup. All 76 focused checks passed, including six real disposable PostgreSQL 17 cases for repeat safety, inactive accounts, conflicting subjects, additional permissions, shared roles and rollback on audit failure. Ruff passed. The owner supplied the successful live macOS run on 2026-12-30. The helper verified the staging Keycloak issuer and studio-demo subject through desktop PKCE, checked PostgreSQL 17 over verified TLS at revision 0001_identity, and committed or confirmed the exact read-self-only mapping.

| GET /api/v1/users/me on staging API cf141a5 | HTTP | Request ID |
|---|---|---|
| Anonymous | 401 | `041aced3-0cc7-4677-8b66-78e7799ca2fe` |
| ID token | 401 | `c6d55fc4-1fb5-452d-9221-73384384f186` |
| Studio Demo API access token | 200 | `fb845d97-289d-4b7e-a891-5408823085ae` |

The returned profile matched the mapped account. Exactly one identity.read_self audit row matched the successful request ID, actor and target. This command exercises the desktop browser flow and hosted API. The separate Qt check is recorded below.

### Desktop staging session

On 2026-12-30 the macOS [PySide6 staging check](docs/runbooks/DIGITALOCEAN_STAGING.md#desktop-staging-session) passed against the deployed API. The initial process signed in via browser PKCE, displayed Studio Demo and saved the access token in an isolated native Keychain entry. A second process restored the hosted profile and signed out. The entry was absent and a third process reopened signed out. The unauthenticated profile request returned HTTP 401 with request ID `1624a8ac-627a-4e62-a501-841c569bb786`. This covers local sign-out, not provider session termination or token revocation.

### Private staging R2

The owner approved a free-allowance-only probe. Cloudflare reported 44 Class A operations, 12 Class B operations, zero stored bytes and zero billable usage before provisioning. Created STAGING_BUCKET_NAME in Standard storage with public access disabled. Created two staging-bucket-only user tokens with 24-hour lifetimes for the [private staging probe](docs/runbooks/DIGITALOCEAN_STAGING.md#private-staging-r2-probe). All 22 local storage tests passed. On 2026-12-30 the owner reported a successful live round trip. The local resolver rejected the wrong actor and object. R2 denied unsigned access, returned the expected 256 bytes through the signed URL and denied it after expiry. The probe removed the synthetic object and verified the bucket was empty. Cloudflare showed 0 B, public access disabled and no billable usage at review. Both temporary staging tokens were revoked and a refreshed inventory showed no User API tokens. The earlier account token for the separate test bucket was left untouched. The check used the storage adapter locally and did not exercise a deployed download endpoint.

### Database recovery drill

On 2026-12-30 the owner approved two synthetic markers, one isolated point-in-time copy and its cleanup within four billed hours, capped at $0.10 before tax. Approved recovery targets are 60 minutes for service and 15 minutes for lost writes. DigitalOcean's dashboard offered latest-transaction and EST point-in-time options. The connector returned 403 when listing backups. The isolated local recovery rerun passed in 33 ms with a 15,940-byte synthetic archive and detected excess access. Seven recovery helper tests passed.

The [database drill](docs/runbooks/RECOVERY.md#phase-01-isolated-database-recovery-drill) passed on 2026-12-30. All times UTC. The restore targeted 20:47:08, was submitted around 20:49:10 and was editable by 20:54:31. The copy inherited both service rules during provisioning. Removed both on the copy, confirmed workstation-only access and verified TLS 1.3. The read-only receipt matched the source marker ID at 20:56:44, about 7 minutes 35 seconds after submission. Only recovery.before survived. The synthetic gap from that marker to the source check after the second commit was 6.42 seconds. PostgreSQL 17, revision 0001_identity, ownership, audit trigger, permission checks, nine CONNECT boundaries, Keycloak users, operator OTP enrollment and disabled bootstrap passed.

The original cluster retained all three trusted sources. API health and Keycloak discovery returned HTTP 200. The temporary cluster was removed and confirmed absent by 20:57:59. Estimated one billed hour at about $0.023 before tax. No separate charge was visible at review. No traffic was switched. The drill did not measure recovery through a fresh sign-in or actual incident data loss.

### First-deployment API recovery

On 2026-12-30 the owner approved the [API access drill](docs/runbooks/RECOVERY.md#first-deployment-api-access-drill). All times UTC. The initial API deployment aa7a09df-6b04-49b2-9346-f1846e450639 had no earlier release. DigitalOcean recorded maintenance enablement at 21:01:57 (b35064d9-568a-4f34-b57f-6d8284145274) and disablement at 21:02:22 (ec076fc7-4150-498c-977b-0da9260f20f5). The latter reached ACTIVE at the original Flask commit cf141a5. Keycloak stayed on d486823e-f4c5-45db-9438-c2f31d020379 at 6c80cb5. The source database remained in use.

| UTC observation | GET health | Anonymous GET users/me |
|---|---|---|
| 21:01:27 baseline | 200 `f9a6992c-28e2-4e0b-aa2e-0b10bbc85c07` | 401 `a819576b-5c25-4e54-82dd-465c790f0784` |
| 21:02:16 maintenance | 503 HTML | 503 HTML |
| 21:03:00 reopened | 200 `4750fb0a-aaad-4eaf-89bd-b0d91dbf8ab3` | 401 `324da3de-c66e-4135-aa8f-f9a356e7f225` |

Both normal responses used no-store. The edge returned 503 without application request IDs through the 21:02:53 sample. Normal responses were observed 38 seconds after requesting reopening. This measures access restoration on the same build. No earlier code release or database cutover was exercised.

The first fresh sign-in attempt timed out waiting for the browser callback. The fresh retry passed by 21:05:39 UTC, 3 minutes 17 seconds after the reopen request including the first timeout. Desktop PKCE, the staging issuer, studio-demo client and account checks passed. The hosted API returned no-store responses for all three requests.

| Profile request | HTTP | Request ID |
|---|---|---|
| Anonymous | 401 | `eae60379-eb3e-46f6-b31b-e7f85534acc6` |
| ID token | 401 | `c59f8ab6-f965-4c62-a241-4d9b90d99678` |
| Access token | 200 Studio Demo | `59ebdd06-140a-4283-a421-d797d4203cb1` |

The smoke check verified the profile name and UUID format without a privileged database lookup. The owner authorized the drill and participated in sign-in. Phase 01 acceptance remains pending. Ruff passed and 33 staging tests passed with six isolated database tests skipped.

### Interactive Windows staging check

Pending as of 2026-12-30. The owner confirmed no Windows desktop is available. The [Windows staging check](docs/runbooks/DIGITALOCEAN_STAGING.md#interactive-windows-staging-check) is prepared in the ignored dist/Cykord-Windows-Staging.zip archive. SHA-256 at preparation was `8593c7d79b94ee4be93f1db8e596a410d54641874eb5dc426f334d1460ea1766`. The macOS desktop suite passed 24 tests with localhost enabled. A first sandboxed package probe encountered a Keychain error and closed before the worker finished. The extracted signed-out check then passed on macOS with native Keychain access and a fresh isolated entry. Windows launcher execution, interactive login, credential persistence and removal still require Windows evidence.


### Phase 01 request limits

The working tree implements [API throttling](docs/runbooks/LOCAL.md#api-request-limits) and OpenAPI 1.1.0. The seven focused cases cover all three routes, rolling expiry, address handling, parallel admission and capacity. All 142 web tests and 24 desktop tests passed locally, including the PostgreSQL migration cycle. Ruff and formatting passed. Reports are under `.local/verification/phase01-limits/`. The [staging API](https://github.com/cykord/cykordmedia/commit/501b53a8745a990fd14ded808a9bfb1deffa1c11) now runs 501b53a. Local in-memory counters are independent per worker and reset on restart. A loopback Gunicorn check confirmed 60 anonymous 401 responses, then 429 with Retry-After 60 and a matching request ID. Health returned 200 while limited. Profile access resumed with 401 after 61 seconds.

DigitalOcean reported ACTIVE for 501b53a. Thirty focused tests passed against the deployment package. On 2026-12-31 UTC the staging profile returned 60 anonymous 401s followed by 429 at 00:39:47 (request `360aa778-c9ee-4a9d-91a9-669580a79814`, Retry-After 44). Health stayed at 200. Profile returned 401 again at 00:40:33. A fresh studio-demo PKCE login verified anonymous and ID token denial and access token success (200, `416b82af-91e2-4b2c-a80c-f452a2f6199c`). The same workstation's IPv6 request also received 429. The repeat at 00:46:26 returned 429 (Retry-After 54), health 200 and recovery at 00:47:21.

On the final comparison, the workstation received 60 anonymous 401 responses, then 429 at 00:52:51 UTC (request `22f55b42-bed2-43a1-94ac-083f16d61d32`, Retry-After 54). Health returned 200. The owner reported `http_401` on cellular during that same window, confirming different quotas for these two networks. Workstation access returned to 401 at 00:53:46. The workstation's IPv4 and IPv6 paths were not established as different public clients.

### Main branch protection

On 2026-12-30 the owner authorized [Protect main - Foundation CI](https://github.com/cykord/cykordmedia/settings/rules/30940854). GitHub’s effective rules API confirmed that main requires a pull request and an up-to-date branch with passing GitHub Actions checks for web, desktop (macos-latest) and desktop (windows-latest). Force pushes and deletion are blocked. Ordinary pull requests require zero additional reviewers. The extra approval for unattributed changes remains enabled. The rule was configured with an empty bypass list. Main stayed at c6463178 and neither staging deployment branch matched. The owner authorized an isolated [PR #1](https://github.com/cykord/cykordmedia/pull/1) from 16af8a8. At 3959d30 the [required web job](https://github.com/cykord/cykordmedia/actions/runs/52873030943/job/163682919708) reported 42 passes and only the intentional assertion failed. GitHub disabled Merge pull request. This drill exercises branch protection on the published foundation. The limiter tests and staging helpers remain local.

Both desktop jobs passed in the [failing PR workflow](https://github.com/cykord/cykordmedia/actions/runs/52873030943). The duplicate macOS push job was still queued when the merge button was checked. Removing just the temporary test produced ff91446, identical to 16af8a8 at tree `d641a7c1d2c458714cb7512cab04a9fa1f46e3da`. All three [cleanup PR jobs](https://github.com/cykord/cykordmedia/actions/runs/52874295305) passed. The earlier duplicate macOS push job ended cancelled. All three [cleanup push jobs](https://github.com/cykord/cykordmedia/actions/runs/52874289572) passed. At 01:01 UTC on 2026-12-31 GitHub showed six successful checks, Ready to merge and an enabled merge button. PR #1 remains open and unmerged. Main stayed at c6463178.

### Phase 01 candidate rehearsal

The candidate worktree passed 143 web and 24 offscreen desktop tests on macOS, including the six disposable PostgreSQL profile tests and a deployment inventory check. The test script now provisions the empty profile trial automatically. The PostgreSQL migration cycle, recovery including the negative control, live Gunicorn health check, dependency consistency, Ruff and formatting passed. This rehearsal reused existing Python environments. The OpenAPI 1.1.0 diff adds 429 responses for all three routes with retry metadata. Hosted candidate CI and owner acceptance are separate checks.
