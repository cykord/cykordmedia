# Phase 01 · Restore through authenticated profile

**Closed · 2026-12-31 Eastern.** The temporary cluster was deleted. Both 1231 and 1231b are retired. Preserve their receipts. Obtain fresh approval and pin a new target, prior pair and receipt directory before any repeat. The following settings document the closed attempt. The owner approved one NYC1 copy named `cykord-staging-pg-drill-1231b` after preflight, two synthetic source audit markers, copy-only access restrictions and credential changes, session and signing-key isolation, local sign-in and deletion of that copy. The owner accepted temporary inheritance of the three source firewall entries during provisioning. The prior database restore and API reopening were separate drills. This rehearsal ends with a fresh desktop login and an audited profile read against the restored databases. It tests the staging backup and application path on an alternate host. Public routing, App Platform rebuild time, regional failover, production traffic and media restoration remain outside this result.

## Recommendation and cost

Use one temporary NYC1 PostgreSQL 17 Standard Basic Regular primary (1 GiB RAM, 1 vCPU, 10 GiB SSD). Run independent Keycloak 26.8.4 and Flask processes on the operator's Mac. Bind to loopback only. Use the copy's TLS endpoint with its CA and a single workstation /32. Keep both live services on the original database. Use no standby, autoscaling, new app, Droplet, DNS record or R2 operation.

[DigitalOcean's database table](https://www.digitalocean.com/pricing/managed-databases) lists $0.02254/hour for this size. [PostgreSQL billing](https://docs.digitalocean.com/products/databases/postgresql/details/pricing/) rounds partial hours up. Seven-day PITR is included and the new cluster is billed separately. Baseline staging remains $50.15/month at its recorded configuration. All numbers below are incremental USD before tax.

| Time the copy exists | Billed hours | Estimated cost |
|---|---:|---:|
| Up to 60 minutes | 1 | $0.02254 |
| Over 60 through 120 minutes, planning allowance | 2 | $0.04508 |
| Over 120 through 180 minutes | 3 | $0.06762 |
| Over 180 through 240 minutes, contingency only | 4 | $0.09016 |

**Historical ceiling USD 0.10 before tax for 1231b.** Recheck actual console pricing and region immediately before submission. Stop if the quote or applicable rate cannot be verified within budget. This is an operator limit, not an enforced cap. Start a separate billing timer at submission. Aim for deletion within 90 minutes. If verification is incomplete at 60 minutes from incident declaration, record a missed objective and start cleanup immediately. Escalate unconfirmed deletion immediately and again at three hours. A fifth billed hour would total $0.11270. Never assume shutdown of local processes ends billing.

If native hosting must be measured, price a separate exercise first. [App Platform](https://docs.digitalocean.com/products/app-platform/details/pricing/) lists $25/month for the 2 GiB Keycloak size and $10/month for the fixed 1 GiB API. At 672 hours per billing period, four hours of both apps plus the database would be about $0.30 before tax, excluding extras. This would require independent ingress, isolation and deployment review.

## Readiness gates before spending

- Owner acts as incident lead, spending approver and reviewer. Operator runs the drill and owns cleanup. Arrange an uninterrupted window, browser and authenticator access, synchronized UTC clocks and an owner available for fresh sign-in. Identify a second person with cleanup access if available.
- Obtain separate written approval for two append-only synthetic source markers, one billed copy, copy-only networking, credential resets, session revocation, identity changes, local services, verification and deletion of that exact copy. Do not reuse approval from the previous drill. No source firewall, code, credential or routing changes.
- Confirm current backups, version, restore range, quota and access to view, isolate and delete a copy before marking. Use synthetic data only. Record source ID, service commits, trusted sources and baseline discovery, health 200 and anonymous profile 401 privately. Stop on unexpected data or unhealthy staging. Confirm no existing resource matches the unique run name.
- **Prepare and dry-run the adapters offline first.** The existing scripts are pinned to the prior restore name, receipt files and hosted issuer. Do not rerun them unchanged. Use new exclusive receipt paths under an ignored per-run directory and an exact copy name such as `cykord-staging-pg-drill-<UTC-run-id>`. Preserve previous evidence. Reject source-as-target, reused receipts, unverified TLS and ambiguous names. Exercise these negative cases against disposable local fixtures. Require a successful local PKCE profile and cleanup before purchase.
- Use the same Flask package as 501b53a, single worker and four-connection pool, and Keycloak version from 6c80cb5. Verify deployed revisions before the run. Use separate drill entry points. The staging launchers require private hostnames and pin hosted origins. Keep those guards intact. Pin new HTTPS loopback origins on unused ports and verify certificate, issuer, JWKS, audience and callback state. Use a new browser profile and no persistent token storage. Restrict outbound connections to the copy and loopback. Disable mail, webhooks, external identity brokers and background delivery. Never connect from the desktop directly to PostgreSQL.
- Validate a copy-only administration and session invalidation method in advance. Keep bootstrap disabled. The method must clear restored sessions and offline grants, replace copied signing credentials for new issuance and isolate credentials without changing the source. If any of these cannot be demonstrated offline, **stop before purchase**. Use no public admin console. Never export private signing keys. Preserve the operator's enrolled MFA and the synthetic user's subject.
- The prior copy inherited staging service firewall entries. Confirm inherited rules are acceptable for the provisioning interval and can be narrowed promptly. If continuous workstation-only isolation is required and cannot be guaranteed, stop. Do not broaden source access.

## Read-only source preflight

On the prepared Mac, run `.venv-web/bin/python -m scripts.service_preflight` from the repository root in an interactive terminal. The private directory `.local/staging/service-1231b` must have mode 0700 and may contain only the local preflight launcher. The existing source host file and downloaded source CA must be available. Enter only the source database passwords for `cykord_migrator` and `keycloak_app` at the two hidden prompts. Keep the copy CA separate.

The script uses two read-only, verify-full PostgreSQL connections. It checks the schema and audit trigger, CONNECT boundaries, demo mapping and permissions, database clock, subject match, enrolled operator OTP, disabled bootstrap, user inventory and selected integration settings. Stop on any mismatch. A passing result does not establish restore quota, outbound isolation, copy credentials or end-to-end recovery. Do not start the timer with the previous drill's launcher.

## TLS checks for the next attempt

The 1231b restore supplied the same CA as the source. Keep separate CA downloads. Compare the displayed cluster IDs and exact hosts with the creation receipt. Before requesting copy passwords the launcher negotiates PostgreSQL TLS without login, validates both chains and hostnames, requires distinct server public keys and checks each exact DNS name appears only on its own certificate. Database connections still require verify-full. See [DigitalOcean PostgreSQL TLS guidance](https://docs.digitalocean.com/products/databases/postgresql/how-to/secure/).

On a timeout, check the copy status, public host and workstation rule. Stop and clean up on failed identity checks. Never broaden the firewall or edit a certificate to pass a check. The revised check has passed locally and on the source only.

## Managed launcher

The owner confirmed the source preflight. The approved run uses `.local/staging/service-source-id` for the original cluster UUID and `.local/staging/service-1231b` for exclusive receipts. Never reuse a marker receipt. Keep the prior 1231 receipt in place for the read-only comparison. The 1231b launcher requires a session lock and an exact match to the last committed pair. If the guard stops, inspect the audit log before retrying. Never submit a prior timestamp for the 1231b copy. From the repository root, `.venv-web/bin/python -m scripts.check_recovery_transport` tests five concurrent TLS streams with a disposable Docker fixture. Check that loopback port 9443 is free and the original workstation certificate is valid.

Launch `.venv-web/bin/python -m scripts.managed_recovery cykord-staging-pg-drill-1231b` only for the approved run. Enter the original migrator and Keycloak database credentials at the hidden prompts. Complete the staging sign-in. The launcher matches the signed session identifier exactly against the restored sessions. If sign-in stops, share only the sanitized diagnostic. Inspect the receipt and latest audit pair before retrying. The launcher verifies the original subject, writes the two audit markers and waits for the operator. Keep the terminal open. Check the point in its receipt against the EST form. The operator is responsible for provisioning, firewall restrictions, rotating copy credentials and deletion. The local alarm cannot stop billing.

Compare cluster UUIDs, name, host and price in the console. Save the copy CA separately. Enter the copy UUID, public hostname, separate CA path, new copy database credentials and a unique temporary demo password locally. The isolated namespace has no external interface. Only the fixed database relay connects to the copy. The loopback sign-in relay starts after session and signer isolation. Sign in with the copy-only demo password. Inspect the profile receipt, check the original services and follow cleanup below even on failure.

## Timed procedure after approval

1. Pause discretionary staging writes, without interrupting the apps. Generate a run UUID. Commit `recovery.before` on the source and capture its database timestamp. Choose a whole-second UTC restore point strictly after the confirmed commit, wait past it and commit `recovery.after`. Confirm both source markers. Record the source clock immediately afterward as incident time T0. Start the recovery timer here, before submitting the restore. Keep all timestamps and the displayed console timezone.
2. Follow [DigitalOcean's restore procedure](https://docs.digitalocean.com/products/databases/postgresql/how-to/restore-from-backups/) once. Select the exact point between commits, unique target, approved size and region. Record submission time and returned ID. On timeout, inspect inventory before retrying. Never submit a second copy. Compare source and copy IDs, names and endpoints before any changes.
3. As soon as editable, restrict **only the copy** to the workstation /32. Verify the original rules are unchanged. Rotate copy-only database credentials, verify the copy CA and hostname with verify-full, and check current database and role on each connection. Stop if the copy cannot be positively identified.
4. Before application writes, check PostgreSQL 17, 0001_identity, ownership, audit immutability, nine CONNECT results, read-self-only grants, enrolled operator OTP and disabled bootstrap. Only the before marker must exist on the copy. Measure the interval from that marker to T0. Never use restore duration as the data-loss measure.
5. Start isolated identity administration with user traffic blocked. Invalidate restored Flask sessions and Keycloak sessions, offline grants and refresh paths. Apply the rehearsed signing-key isolation and copy-only synthetic credential reset. Confirm no staging issuer URL overrides the drill issuer. Verify a unique recovered identity by original issuer and subject, then change only that mapping's issuer on the copy under reviewed, audited controls. Require the same user UUID, unchanged subject and exact permission set. No new accounts, schema upgrades or realm imports.
6. Start the recovered API with copy-only runtime credentials and drill issuer. Confirm issuer metadata, S256, health 200, anonymous 401, ID token 401 and denial of a staging-issued token. Confirm a pre-restore session cannot authenticate. Have the owner perform a fresh studio-demo browser login via desktop PKCE. Require HTTP 200, the original synthetic UUID and a matching new audit event on the copy. Confirm the request ID is absent on the source. Record T1 after these checks. Avoid storing bearer tokens, OTPs, secrets or raw connection data in evidence.
7. Pass only if T1 minus T0 is at most 3,600 seconds, the marker interval is nonnegative and at most 900 seconds, and all security and cleanup checks pass. The marker interval bounds this controlled synthetic workload only. Record missing evidence as incomplete. Report actual elapsed times on failure.

## Abort and cleanup

On any mismatch, timeout, source impact or excess cost risk, stop testing and begin cleanup. No cutover occurs. Stop local clients and services, clear trial sessions, temporary credentials and the temporary browser profile. Recheck copy ID against the saved creation receipt and source ID. Delete only that approved copy. If IDs conflict, pause deletion and alert the owner. Verify absence in inventory and check billing when posted. Confirm original database rules, both service revisions, discovery, health 200 and anonymous 401. Retain source audit markers. Never roll back or delete source data.

## Evidence record

Duplicate this table in the ignored run directory. Use UTC ISO timestamps. Add only sanitized results to project status.

| Evidence | Observed |
|---|---|
| Operator, reviewer, approval reference, cost ceiling | Pending |
| Run ID, versions, source baseline and copy ID verified distinct | Pending |
| Before timestamp, target, after timestamp, T0 | Pending |
| Submission, ready, isolation verified, database verified | Pending |
| Marker presence, synthetic RPO seconds, grants and MFA | Pending |
| Sessions invalidated, issuer isolation, negative checks and request IDs | Pending |
| Login, 200 request ID, copy audit match, source absence, T1 | Pending |
| RTO seconds, target decisions, exceptions | Pending |
| Copy deletion confirmed, original checks, billed hours, estimated and actual charge | Pending |
| Reviewer decision and remaining scope | Pending |

## Free offline rehearsal

From the repository root on the prepared Mac run `.venv-web/bin/python -m scripts.offline_recovery`. This needs a local Docker socket, the reviewed Flask commit 501b53a in Git, the existing Python web environment and cached images postgres:17, quay.io/keycloak/keycloak:26.8.4 and cykord-flask-rehearsal:latest. Docker pulls are disabled. The Flask image provides Python dependencies. The runner loads the app package from the pinned Git tree. No DigitalOcean token, local admin.env, real credentials, DNS changes or cloud backup is needed. Leave the terminal open for cleanup.

The [first successful run](../../PROJECT_STATUS.md#offline-service-recovery) used a synthetic operator OTP record. Keycloak 26.8.4 returned HTTP 200 for realm logout. A consent deletion attempt returned 404 for the desktop client. The final trial lists and revokes any remaining offline sessions directly, verifies empty session lists and tests both refresh tokens for rejection.

The runner uses a new source PostgreSQL cluster, a separate target and isolated Keycloak servers in a shared loopback namespace with Docker networking disabled. Both synthetic databases are dumped between markers while the application workload is quiet. The timer starts after the second marker and includes target startup, logical restore, credential and session changes, browser-form PKCE simulation and the copy-only audit check. A different TLS root and the source migrator password must fail against the target. The recovery administrator exists temporarily on the copy and must be disabled before the final profile read. The operator OTP is a synthetic credential record. The test does not involve the owner's authenticator.

Keep the run ID and sanitized output. Require an exit code of zero and the final receipt under `.local/verification/service-recovery/<run-id>/`. An empty run directory is an incomplete attempt. The launcher stops the exact containers it created and checks their run label. After an interrupted run, inspect only containers carrying that exact `cykord.offline` label and confirm ownership before cleanup. Never prune shared Docker resources.

This rehearsal uses two local logical dumps rather than a managed cluster point-in-time restore. It cannot establish cloud recovery times, production data loss, workstation firewall isolation or availability of managed database privileges. The staging services stay unchanged. Keep the paid approval gate in place.
