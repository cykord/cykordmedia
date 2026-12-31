# Phase 01 · DigitalOcean staging proposal

Before using either deployment launcher, restore the approved local inventory at `.local/staging/targets.json` from the operator's protected copy. It contains four string fields, `project` (project UUID), `vpc` (VPC UUID), `auth` (Keycloak app UUID) and `network` (VPC CIDR). The launchers compare the sorted JSON fingerprint before asking for credentials. Stop on a mismatch and review the account, project and network. Changes to the approved inventory require review. Keep the file out of Git.

Use the approved private staging bucket name in place of STAGING_BUCKET_NAME. The probe checks the name against a pinned fingerprint before it contacts storage.

Prepared 2026-12-30 for owner review. **One primary database created. The owner approved one additional Keycloak service at $25/month.** The owner subsequently approved one $10/month Flask service. Additional resources and production remain outside this approval. Use synthetic identities and files throughout. The proposed trial tests desktop sign-in, API authorization, private storage and disaster recovery.

## Budget decision

Allow seven days from the first billable resource through teardown. Reserve four billable hours within that window for an additional restored database. Recheck the region, sizes and checkout prices before requesting spending approval.

| Resource | Proposed allocation | Seven days (USD) | Monthly (USD) |
| --- | --- | ---: | ---: |
| [App Platform](https://docs.digitalocean.com/products/app-platform/details/pricing/) · Flask | One fixed shared vCPU instance, 1 GiB | 2.50 | 10.00 |
| App Platform · Keycloak | One shared vCPU instance, 2 GiB | 6.25 | 25.00 |
| [Managed PostgreSQL](https://www.digitalocean.com/pricing/managed-databases) | Basic Regular, one node, 1 GiB RAM, 10 GiB storage | 3.79 | 15.15 |
| Temporary restore cluster | Same size for four hours, once | 0.09 | — |
| [Cloudflare R2 Standard](https://developers.cloudflare.com/r2/pricing/) | Small synthetic objects within unused account allowances | 0.00 | 0.00 |
| **Total before tax and extras** | | **12.63** | **50.15** |

App Platform estimate uses 168 of 672 billable hours within one billing period with unchanged component names. [PostgreSQL billing](https://docs.digitalocean.com/products/databases/postgresql/details/pricing/) rounds up to whole hours. The calculation is $35 × 168/672 + $0.02254 × (168 + 4) = $12.62688. A continuous month excludes the one-off drill. R2 assumes spare monthly allowances of 10 GB-month, 1 million Class A and 10 million Class B operations across the account.

Use provider HTTPS hostnames. Exclusions include tax, excess traffic, storage and requests, extra builds or jobs, registry fees, custom domains, independent backup storage and staff time. Propose a **$15 review threshold** for the trial. Budget alerts cannot guarantee a hard cap. Assign an operator and agree on the stop time and teardown authority in advance. Check spend daily and pause expansion if projected charges exceed the threshold.

A 512 MiB Flask instance would reduce monthly cost to $45.15 if memory tests support it. A 2 GiB database at $30.45 would bring the recommended setup to $65.45 monthly if connections or memory become tight. Keep 2 GiB for the initial JVM trial based on [Keycloak sizing guidance](https://www.keycloak.org/high-availability/single-cluster/concepts-memory-and-cpu-sizing). Measure startup and sign-in peaks before resizing. Obtain approval for any increase.

## Database configuration

The owner confirmed account setup, project creation and alerts. The supplied screenshots show the following selections. Use the existing cluster.

| Field | Proposed selection |
| --- | --- |
| Project and cluster | cykordmedia-staging / cykord-staging-pg |
| Engine | PostgreSQL Standard Edition 17, matching local Compose |
| Region and network | NYC1, VPC intended for both staging apps |
| Size | Basic shared CPU, Regular, 1 vCPU, 1 GiB RAM, 10 GiB storage |
| Extras | No standby, storage autoscaling or paid add-ons |

The quote showed $0.023/hour rounded and $15.15/month including storage. The latest [Network Access](https://docs.digitalocean.com/products/databases/postgresql/how-to/secure/) screenshot shows a green cluster indicator and one temporary workstation IPv4 /32 rule. Replace temporary access with verified service rules before removing the workstation rule. Verify the server hostname with the cluster CA and sslmode=verify-full before running any SQL. If the trial spans two billing months, track cumulative spend across both months independently of the monthly alert.

### Connection isolation before migration

The initial check found CONNECT on all three databases for each service role. Review the effective permissions after revoking PUBLIC and direct service CONNECT and granting the intended connections in a single transaction. Review the proposed direct CONNECT grants for other logins that would lose existing access. The observed counts are three on each staging database and two on defaultdb. Roll back on unexpected recipients. Preserve existing administrator and provider access. Stop if other logins would lose access. Future users need explicit grants. Check all nine combinations again from a fresh session.

| Login | cykord_staging | keycloak_staging | defaultdb |
| --- | --- | --- | --- |
| cykord_app | Yes | No | No |
| cykord_migrator | Yes | No | No |
| keycloak_app | No | Yes | No |
| doadmin | Yes | Yes | Yes |

The owner reported all nine service CONNECT results matched this matrix after remediation. Administrator access was outside that check. Before migrations, verify actual TLS logins individually and inspect database CREATE, TEMP, public schema rights and existing objects. Record no passwords or connection strings.

Revision 0001 creates identity and system schemas. Review temporary database CREATE for the migration role and a dedicated Alembic version schema. Keep runtime schema creation disabled. The current API needs user and permission lookups, session reads, session insertion and revocation, and audit inserts. Review table and column grants after migration. Keep Keycloak schema creation separate from the API database.

### Approved identity bootstrap

The three reported rows show TEMP and public USAGE, no database or public CREATE, and zero target schemas, public table-like relations or writable schemas. Leave TEMP unchanged. Recheck immediately before execution.

**Owner approval** covers only cykord_staging and [0001_identity](../../apps/web/migrations/versions/0001_identity.py). Exclude Keycloak, defaultdb, production, application deployment and new resources.

1. Confirm backup and recovery options, a maintenance window, no concurrent migrator sessions and the intended hostname. Never share credentials. Test failure cleanup before enabling the staging path.
2. Grant database CREATE to cykord_migrator only during bootstrap. This [PostgreSQL privilege](https://www.postgresql.org/docs/17/ddl-priv.html) also permits publications and trusted extensions. Use a dedicated Alembic version schema named alembic. Let the revision create identity and system. Keep public CREATE disabled.
3. Apply only the pinned revision and the following reviewed grants as cykord_migrator in one transaction. No application data or demo identities are part of this change.

```sql
REVOKE EXECUTE ON FUNCTION system.protect_audit() FROM PUBLIC;
GRANT USAGE ON SCHEMA identity, system TO cykord_app;
GRANT SELECT (id, display_name, issuer, subject, active) ON identity.users TO cykord_app;
GRANT SELECT (user_id, role_id) ON identity.user_roles TO cykord_app;
GRANT SELECT (permission_id, role_id) ON identity.role_permissions TO cykord_app;
GRANT SELECT (id, code) ON identity.permissions TO cykord_app;
GRANT SELECT (user_id, token_digest, revoked_at, expires_at),
 INSERT (user_id, token_digest, expires_at), UPDATE (revoked_at)
 ON identity.sessions TO cykord_app;
GRANT INSERT (actor_id, action, target_type, target_id, request_id)
 ON system.audit_logs TO cykord_app;
```

4. On success or failure, revoke the temporary database CREATE as administrator and verify it is absent. A lost connection requires independent verification and cleanup before retrying. The migrator retains ownership of its own schemas and objects. Keep its credentials out of runtime configuration.
5. Verify version, grants, ownership, audit trigger, API operations and denied writes. Roll back the transaction on failure before commit. After commit, stop writes and follow the [recovery plan](RECOVERY.md) if needed. The revision permits downgrade only on cykord_test.

The disposable PostgreSQL 17 rehearsal used Alembic-rendered upgrade SQL and a simulated version table. Profile lookup, permission check, session creation, lookup and revocation, and audit insertion succeeded. PostgreSQL denied schema creation, public and identity table creation, version reads, user updates, role assignment deletion, audit reads and deletes, and session expiry updates. This rehearsal did not exercise a staging runner or provider recovery.

**Completed on cykord_staging on 2026-12-30.** The owner supplied the successful runner output. Temporary CREATE removal passed before commit. Post-commit checks verified revision 0001_identity, ownership, the audit trigger and runtime access. Do not repeat this bootstrap on the existing database.

#### Operator procedure

The [one-time runner](../../scripts/staging_identity.py) uses the existing web environment. The normal Alembic command remains local-only. No Keycloak or deployment credentials are needed.

1. Pause staging writers and close other migrator sessions. In the cluster Overview, inspect **Actions → Restore from backup** for a usable pre-change recovery point. Record the UTC time privately. Do not submit a restore or provision another cluster. If [recovery](https://docs.digitalocean.com/products/databases/postgresql/how-to/restore-from-backups/) is unavailable, stop here.
2. From the repository root, run `.venv-web/bin/python scripts/staging_identity.py` in a trusted terminal. Use the direct public hostname for cykord-staging-pg, port 25060 and this cluster's downloaded CA file. Stop on a port mismatch. The default CA path is ~/Downloads/ca-certificate.crt. Use the hidden prompts for doadmin, cykord_migrator and cykord_app. Never put passwords in shell arguments, logs or chat.
3. The runner verifies TLS, the session and current roles, PostgreSQL 17, the database, effective CONNECT matrix, schema baseline and revision digest. It takes a session advisory lock. A separate administrator session grants CREATE temporarily. The migration transaction includes the Alembic version table, pinned upgrade, grants and object checks. CREATE removal is verified before commit. After commit the runner repeats object checks and makes a read-only API query. Record the completion lines and timestamp without connection details.
4. On interruption, keep writers paused. Administrator grants are separate transactions. If the process or network fails during cleanup, check the following as doadmin over verified TLS in cykord_staging before any retry.

```sql
SELECT current_database(), current_user,
       has_database_privilege('cykord_migrator', current_database(), 'CREATE'),
       to_regnamespace('alembic'), to_regnamespace('identity'), to_regnamespace('system');
```

If the temporary grant remains after an interrupted run, verify the target and that the runner has stopped, then revoke only that grant with `REVOKE CREATE ON DATABASE cykord_staging FROM cykord_migrator` and repeat the check. If any target schema exists, inspect version and ownership as the migrator. Never reapply blindly or drop schemas. A post-commit verification error is not a rollback.

The full runner was separately exercised on disposable PostgreSQL 17 over TLS. Forced SQL failure rolled back the schemas and removed temporary CREATE. Success, repeat rejection, wrong-host and wrong-CA rejection and nine runtime denials passed locally. See the [separate managed database drill](../../PROJECT_STATUS.md#database-recovery-drill) for provider evidence.

## Keycloak deployment

Approved for one NYC instance of cykord-staging-auth on [App Platform](https://docs.digitalocean.com/products/app-platform/details/pricing/), 1 shared vCPU and 2 GiB. Combined database and auth estimate is $40.15 per continuous month before extras. The spending alert does not stop services.

1. The isolated deploy/keycloak-staging branch is published and verified accessible without GitHub credentials. It contains only Dockerfile, start.sh and cykord-staging-realm.json. The local launcher verifies the exact remote commit 6c80cb57f524e75b476e83d203922217e57126f8. Keep this branch fixed during deployment. Do not merge it. The public Git source uses a branch, so changes to that branch before a future rebuild require fresh review.
2. The plugin can check app status and VPCs. Its OAuth credential is unavailable to the local schema and deployment command. Prepare a short-lived [DigitalOcean token](https://docs.digitalocean.com/reference/api/create-personal-access-token/) for the staging team with app:read, [app:create](https://docs.digitalocean.com/reference/api/scopes/app/create/), project:read, project:assign_resource, project:update and vpc:read plus the required actions:read, regions:read and sizes:read dependencies. The [App Platform creation API](https://docs.digitalocean.com/products/app-platform/reference/api/) requires both project write scopes for an explicit project_id. Keep the project explicit to avoid placement in a different default project. Keep the cluster Network Access page open and verify a recovery point is available. Preserve the temporary workstation rule during setup.
3. From the main workspace run `.venv-web/bin/python scripts/deploy_staging_auth.py`. Enter the token privately. The launcher checks [the proposed app](https://docs.digitalocean.com/products/app-platform/reference/api/) using placeholder credentials before requesting database passwords. It requires a positive quote of at most $25/month. An explicit health port or trailing slash rejection can trigger revalidation using discovery on 8080 or normalized prefixes. A creation error never triggers an automatic creation retry. Use the same direct public cluster hostname, port 25060 and downloaded CA as for the successful migration. The hidden password prompts are for keycloak_app and doadmin. The administrator connection creates a dedicated keycloak schema in keycloak_staging. Only keycloak_app receives USAGE and CREATE there. The app receives its own password and the CA as runtime secrets. No administrator password, API token, or local realm credentials go to the app. A failed creation request can leave the empty schema ready for retry.
4. As soon as the private IP appears, compare it with Apps → cykord-staging-auth → Networking → Private Network. Add only that IP as a /32 trusted source in cykord-staging-pg → Network Access. [DigitalOcean VPC instructions](https://docs.digitalocean.com/products/app-platform/how-to/enable-vpc/). Do not add the entire VPC. The startup script waits for a private PostgreSQL connection before starting Keycloak. If port 8080 refuses connections, check the private IP rule and runtime errors first. Once the rule matches and the reviewed branch is unchanged, use the existing app’s [Actions → Deploy](https://docs.digitalocean.com/products/app-platform/how-to/manage-deployments/). The local launcher only monitors an existing app. Never create a duplicate. Check billing even if a build fails.
5. Wait for ACTIVE, HTTPS discovery with the exact staging issuer and blocked management and master routes. The runner monitors an existing same-name app without updating it. Revoke the temporary token after use. On error share only the sanitized error category and deployment phase. Avoid sharing logs with secrets or network details.
6. No administrator or demo user is seeded. Keep the service closed to testers pending a controlled admin bootstrap, MFA enrollment, synthetic user provisioning, PKCE sign-in and audience checks. The accepted ingress prefixes are /realms/cykord-staging and /resources with path preservation. App Platform probes realm discovery on the service port. The Keycloak management interface on 9000 stays internal. If any management path responds publicly, restrict ingress before any account setup.

If the app list is omitted without a count, the launcher checks the staging project resource inventory. Incomplete results stop creation. Report only the failing step and sanitized error.

Keep [custom-domain edge settings](https://docs.digitalocean.com/products/app-platform/how-to/configure-edge-settings/) out of the starter-domain specification. DigitalOcean rejects disable_edge_cache on this domain. Check authentication response cache headers before opening sign-in to testers.

The launcher uses the public CA bundle from botocore for DigitalOcean and issuer checks and the separate cluster CA for PostgreSQL. If HTTPS fails, inspect App Platform for a pending deployment before retrying. Keep certificate verification enabled.

The isolated local test ran the pinned official 26.8.4 image in production mode against disposable PostgreSQL 17 with verified TLS. Discovery returned the expected HTTPS issuer, readiness returned UP and zero users were imported. DigitalOcean built the reviewed commit and confirmed the VPC and runtime secret settings. The subsequent deployment reached ACTIVE. Live discovery and JWKS returned 200. The desktop S256 request returned an uncached login page. Missing PKCE and an incorrect callback were rejected. Public admin, master discovery, readiness and metrics returned 404. No live user authentication or token exchange was attempted.

## Prerequisites before additional spending or deployment

- Before opening staging to testers, review MFA, test accounts, recovery targets, retention and cleanup. Obtain separate spending and deployment approvals. Record the approved commit, operator, reviewer and dates.
- Prepare and review deployment definitions, pinned runtime versions, readiness checks, request limits and an administrative access restriction. Disable automatic deployment. Require passing hosted checks for the release candidate. Demonstrate failure blocking before Phase 01 acceptance.
- Keep the general Alembic guard in place. Review future revisions separately and rehearse rollback on an isolated copy.
- The owner approved recovery targets of 60 minutes to resume service and at most 15 minutes of lost synthetic writes. Agree on timestamped test records and how to measure both. The local restore drill cannot establish these results.

## Proposed rollout after approvals

1. Place two separate apps in NYC and the database in NYC1 on the [matching private network](https://docs.digitalocean.com/products/app-platform/how-to/manage-databases/). Limit database sources to approved services and temporary maintenance access. Use verified TLS with the provider CA. Create separate databases and restricted roles for Flask and Keycloak, with a separate Flask migration role. Deny cross-database access. One node means shared downtime and a shared restore boundary.
2. Budget [database connections](https://docs.digitalocean.com/products/databases/postgresql/how-to/manage-connection-pools/) across all processes. Start with four total Flask connections including overflow and five for Keycloak. Two overlapping deployments could use 18 of 22 available connections. Reserve four for maintenance and verify actual use.
3. Configure Keycloak in production mode with PostgreSQL, a fixed HTTPS issuer, trusted proxy settings and a fresh staging realm. Restrict administration and verify administrator MFA. Register a public desktop client with S256 PKCE and the loopback callback at 127.0.0.1 on an ephemeral port under /callback. Validate redirect restrictions and the API audience. Do not copy local H2 data or credentials.
4. Confirm the existing 0001_identity revision without reapplying it. Deploy Gunicorn from apps/web with wsgi:application and APP_ENV=staging. Store a fresh SECRET_KEY and verified DATABASE_URL in runtime secrets. Configure API_ISSUER, API_AUDIENCE and API_JWKS_URL. Check GET /api/v1/health and verify database and issuer readiness separately before admitting testers.
5. Follow the [R2 isolation guidance](R2_SETUP.md) with a new private staging bucket. Keep the read signer and temporary object-write credentials separate and bucket-scoped. Keep secrets server-side. The local storage script targets a test profile. Review a staging-specific check before use. Give desktops only public API and OIDC settings and use native credential storage.
6. On macOS and Windows, sign in through the system browser, check GET /api/v1/users/me, restore the session and sign out. Verify anonymous and ID-token requests fail, a disabled user is denied, and audit logs contain no tokens. Confirm signed access to a synthetic object, anonymous rejection, expiry and cleanup. Record commit, OS, timestamps and redacted outcomes.

## Recovery and closeout

The [2026-12-30 database drill](../../PROJECT_STATUS.md#database-recovery-drill) used the one approved copy. It was deleted after verification. A further restore or service cutover requires separate approval.

After the first backup is available, follow the [recovery runbook](RECOVERY.md). Write timestamped markers before and after a chosen restore point. [Point-in-time recovery](https://docs.digitalocean.com/products/databases/postgresql/how-to/restore-from-backups/) creates a separate cluster. Isolate it, verify both databases, role boundaries and marker timestamps, and measure time through a successful sign-in and profile read against the recovered services. Keep the source intact. Rehearse return to the previous compatible build or close access on first deployment. Stop writes if schema compatibility is uncertain.

Reject acceptance for unauthorized access, leaked credentials, failed rollback or missed recovery targets. Document deviations and obtain owner review against the [Phase 01 exit evidence](../../PROJECT_PLAN.md#phase-01-exit-evidence). Retain only approved redacted evidence and required backups. Under the agreed cleanup authority, remove the temporary cluster within four billed hours, revoke trial tokens, retire trial resources by day seven and confirm billing has stopped. Preserve all originals and unrelated resources.

## First staging users

The owner approved staging user management after MFA. The one-time localhost setup creates a separate, highly privileged master account. The owner approved temporary bootstrap access and retirement after MFA verification on 2026-12-30. Keep master and admin routes private. The [Keycloak startup bootstrap options](https://www.keycloak.org/server/bootstrap-admin-recovery) only apply on first master realm creation.

1. Prepare three distinct, random 32-character alphanumeric passwords in a password manager for cykord-bootstrap, staging-operator and studio-demo. Use synthetic identities only. Keep all passwords and OTP secrets out of chat and logs.
2. From the repository on the Mac, run `pbcopy < scripts/staging_users.sh`. Paste the whole block once in the DigitalOcean **cykord-staging-auth → Console** Bash session. If an older copy failed with /dev/tty at the first prompt before form submission, copy the revised script again. It preserves interactive input on descriptor 9 and disables echo before prompting. Wait for each hidden prompt and enter the matching password. Do not paste secrets at a shell prompt. The helper uses the local welcome form and bundled Admin CLI, with a private temporary CLI config. It never assigns a staging admin role. If interrupted, retain the bootstrap password and check which accounts exist before continuing. Existing users stop the helper.
3. Open the [staging account console](https://cykord-staging-auth-phfya.ondigitalocean.app/realms/cykord-staging/account/) in a private browser window as **staging-operator**. Change the initial password and enroll an authenticator. Sign out and sign in again to verify the OTP challenge. Leave studio-demo for the desktop trial.
4. Before granting any access, independently check the operator identity, registered OTP credential and cleared required actions. Review the scope of user management and recovery access. Retire temporary master access as agreed and verify the outcome. Never use the master identity for the desktop trial.

## Operator handoff

Run only after the owner confirms a fresh MFA sign-in. The [Keycloak manage-users role](https://www.keycloak.org/docs/latest/server_admin/) covers all user and group management in this synthetic realm, including deletion. Keep real users out. The operator cannot replace a master administrator. Disabling the temporary master account retains its record and closes the current master access path. Future master recovery requires a separately authorized maintenance window with all nodes stopped and the [Keycloak recovery command](https://www.keycloak.org/server/bootstrap-admin-recovery) against the same database. Never edit identity tables directly.

1. Run `pbcopy < scripts/staging_operator.sh` in the Mac repository. Paste once in the running staging auth component's Bash console and press Return. The helper uses the image's bundled Java and Jackson libraries and a temporary source file containing no credentials.
2. At the hidden prompts, enter the original cykord-bootstrap password, the current staging-operator password and a fresh six-digit OTP. The bootstrap login and all admin calls stay on loopback. The operator uses the staging HTTPS token endpoint with admin-cli. Public admin routes remain closed.
3. The helper checks both synthetic users, required actions, OTP enrollment and management roles. It assigns only manage-users, then checks a fresh operator session against the demo user and denied master and client listings. A failure after assignment can leave the role active. Inspect the last message before retrying. Never rerun initial setup to recover.
4. Expect the disable acknowledgement and “Verified rejection of the previous bootstrap session.” If the latter is absent after acknowledgement, treat bootstrap as potentially disabled and investigate before retrying. Report only sanitized status lines. Keep passwords, codes and tokens private.

## Staging browser sign-in check

From the Mac repository, run `studio-env/bin/python -m scripts.staging_login --preflight` to verify HTTPS discovery and local imports. Run `studio-env/bin/python -m scripts.staging_login` when ready for the two-minute callback. Use studio-demo only and change the initial password on first sign-in. Keep passwords in the password manager. Close the browser tab after returning to Cykord Media. Check the terminal result because the callback page alone only confirms receipt of a code.

The desktop environment requests a fresh login and exchanges the code using S256. The web environment reads tokens through a local pipe and checks the access token using the API validator, expected desktop client, synthetic username and UUID subject. It requires rejection of the ID token. The check does not write credentials to the native vault or test a hosted Flask endpoint. Sign out of the staging browser session separately.

## Flask staging deployment

The owner approved one additional fixed NYC 1 GiB service at $10/month and publication of the isolated [Flask branch](https://github.com/cykord/cykordmedia/commit/cf141a52e1c42bc2b0de148371c44a2fa171b43f). No merge, production rollout, storage or restore resource is included. The approved database and two app rates total $50.15/month before tax and extras when active.

The branch contains the Phase 01 runtime from 16af8a8, a four-connection pool without overflow, a digest-pinned Python 3.13 image and pinned runtime dependencies. Gunicorn preloads one process with four threads and a random signing key. Restarts invalidate browser sessions. API bearer tokens use the fixed staging issuer and audience. The deployment has no migration commands. Updates to the application branch require separate review and publication.

1. Confirm the current backup, hosted checks on the source and the approved SHA. The first connector attempt to bind the managed database returned 403 for missing database update permission. Inventory showed only Keycloak. Use the direct private URL path below without expanding database privileges.
2. On the Mac, run `.venv-web/bin/python -m scripts.deploy_staging_api` from the repository. Use the short-lived team token scopes under Keycloak deployment. Enter only the cykord_app password at the database prompt. The launcher reads the cluster hostname from the existing Keycloak spec and the CA from ~/Downloads/ca-certificate.crt. Keep the temporary workstation rule during the read-only check. Runtime secrets are sent directly to DigitalOcean. No staging passwords belong in Git, support logs or chat.
3. The launcher rejects an unexpected Git head, team, project, network or a missing or excessive quote. Check App Platform before retrying any interrupted request. The launcher monitors an existing cykord-staging-api without recreating it. Keep the Keycloak and workstation rules intact. Add only the API's private IP as a /32 trusted source on cykord-staging-pg. Verify the private IP against Networking before saving.
4. Check ACTIVE and the reviewed source commit, then use the API component console to run `python staging.py`. Expect verified TLS, runtime identity and table access. GET /api/v1/health tests liveness only. Check HTTPS health 200, anonymous GET /api/v1/users/me 401, no-store and request IDs. The authenticated profile check needs a separately reviewed mapping for the verified synthetic subject.
5. If a check fails, do not create another service or loosen network restrictions. Inspect sanitized status, disable ingress if authorized and required, and review the failed first release before any new deployment. Revoke temporary access after setup and preserve the database.

### Monitoring after creation

If creation was accepted and the local launcher stopped, check the existing deployment and its commit first. Do not create a replacement. The [DigitalOcean VPC response](https://github.com/digitalocean/godo/blob/master/apps.gen.go) uses objects with an ip field in egress_ips. Both monitors accept those records and single IPv4 strings. Missing addresses can occur during startup. Always compare the current private IP in Networking with trusted sources, especially after a network change. Use one /32 per authorized private address and preserve unrelated rules.

## Synthetic staging profile

The owner approved one active Studio Demo mapping and only users.read_self. No migration, runtime database privilege change or Keycloak administrator grant is involved. Use the staging cluster's direct public hostname in the ignored file `.local/staging/api-db-host` (one line, no port, scheme or credentials), the downloaded cluster CA at ~/Downloads/ca-certificate.crt and the trusted workstation rule. Verify the active app and database before running.

Run `studio-env/bin/python -m scripts.staging_login --link` from the repository. At the hidden Terminal prompt use the cykord_migrator password. Sign in as studio-demo with its current staging password within two minutes. No database password is sent to the browser. The local web environment receives credentials and tokens through a private pipe. Keep secrets and callback URLs out of support messages.

The helper validates the signed access token and expected account, checks anonymous and ID-token rejection, then verifies PostgreSQL 17 over TLS, the migrator login and revision 0001_identity. A short transaction creates the user, dedicated staging_demo role, permission assignment and grant audit event together. The script refuses conflicting or disabled identities, shared roles and extra permissions. A repeat with an exact existing mapping verifies the grant without creating a duplicate. It then checks the live profile, request ID and matching identity.read_self audit event.

If a failure occurs after commit, the grant remains. Inspect the last successful stage and use the same verified account for a repeat. Do not delete audit records, widen the role or rerun migrations. Sign out of the staging browser when done. Any later disablement or removal requires separate approval.

## Desktop staging session

From the repository on macOS, use `studio-env/bin/python apps/desktop/staging.py` for normal interactive staging use. Confirm the title reads Cykord Media · Staging. The launcher sets only public staging API and Keycloak settings for the process and removes the local TLS override. Keep database and R2 credentials out of the desktop. Sign out when finished.

For a repeatable check, use `studio-env/bin/python apps/desktop/staging.py --check`. Sign in as studio-demo within two minutes in the system browser. Allow the windows to close and reopen automatically. The check uses an isolated, randomly named native credential entry. The first process signs in and retrieves the profile. The second verifies restoration against the hosted API and signs out. The third checks that the saved credential is gone and the window opens signed out. The launcher then confirms anonymous profile denial and reports the request ID.

Restoration only works while the saved access token is valid. Desktop sign-out clears the local credential. It does not terminate browser SSO or revoke an issued token. Sign out of the staging browser separately. Windows requires its own interactive check with the Windows desktop interpreter and native credential store.

## Private staging R2 probe

Use the Standard bucket `STAGING_BUCKET_NAME` with public access disabled. Before each run confirm unused account allowances and an empty bucket. Use two separate short-lived R2 User API tokens scoped only to that bucket, Object Read only for signing and Object Read & Write for upload and cleanup. Never enter the Cloudflare token value in an S3 prompt.

Run `.venv-web/bin/python apps/web/check_staging_storage.py --account ACCOUNT_ID --bucket STAGING_BUCKET_NAME` with the actual account ID. Supply the read-only Access Key ID and Secret Access Key first, then the writer pair at the hidden prompts. Keep both credential pages open until the check finishes. No keys belong in chat, Git, the desktop or the hosted API for this standalone test.

The probe checks bucket emptiness, exercises synthetic authorization denials and uploads a conditional 256-byte object. It checks unsigned denial, signed content and expiry, attempts cleanup of only its generated key and checks emptiness again. It uses the application storage adapter locally with a synthetic grant resolver. It does not deploy a hosted download endpoint. If interrupted, inspect the isolated bucket before retrying. Revoke both temporary staging tokens after the check, verify revocation and close the credential tabs.

### Interactive Windows staging check

Build the source archive with `studio-env/bin/python scripts/package_windows_check.py` from the Mac repository root. The script writes `dist/Cykord-Windows-Staging.zip` from eight named files and prints its SHA-256 digest. Transfer only this ZIP privately. It is a staging test with a command launcher. Signed Windows packaging is separate.

1. Use an interactive Windows desktop with Python 3.13, the py launcher, a default browser, internet access and Windows Credential Manager. Check the archive digest using `Get-FileHash .\Cykord-Windows-Staging.zip -Algorithm SHA256` in PowerShell and compare with the build output.
2. Extract all files into a fresh writable folder. Run `check-windows.cmd` as a standard user. It creates a virtual environment inside that folder, installs binary packages from requirements.txt, checks dependencies and selects native Windows Qt. Stop if security controls prevent execution.
3. Confirm the staging window appears. Sign in as studio-demo in the staging Keycloak browser within two minutes. Never enter credentials in the command window. Observe three windows open and close in sequence. Verify the console reports sign-in and credential storage, restoration in a new process, sign-out, removal and a signed-out reopen with HTTP 401. Sign out of Keycloak separately.
4. Record UTC time, Windows version, ZIP digest, visible UI behavior, PASS line and anonymous request ID. If interrupted, inspect Windows Credential Manager for the unique Cykord Media staging check entry from that run. Preserve unrelated entries. Share only sanitized results. Offscreen CI alone cannot close this check.

### Staging rate limits

DigitalOcean activated Flask 501b53a on the existing staging API. It retains the four-connection pool, one Gunicorn worker and one instance. The [route limits](LOCAL.md#api-request-limits) reset on restart. Review shared counters before scaling. Use RATE_LIMIT_SOURCE=digitalocean only behind exclusive App Platform ingress that overwrites [DO-Connecting-IP](https://docs.digitalocean.com/support/where-can-i-find-the-client-ip-address-of-a-request-connecting-to-my-app/). Recheck that clients cannot reach a direct listener before changing networking.

For a bounded check, wait for a quiet minute. Use one staging test address and no credentials. Confirm 60 distinct profile denials (401) within a minute and a 429 on request 61 with a matching request ID, no-store and a positive Retry-After. During the wait expect health 200 and a separate network's anonymous profile 401. After Retry-After confirm 401 on the original address. Run `studio-env/bin/python -m scripts.staging_login --smoke` with studio-demo and expect 401 for anonymous and ID token requests, then 200 for the access token. Record only sanitized results.

## Local Flask candidate · 2026-12-31

From the develop worktree root with the web test environment active, run

```sh
python -m pytest -q apps/web/tests/test_staging_entrypoint.py apps/web/tests/test_rate_limit.py apps/web/tests/test_deploy_staging_api.py
docker build --platform linux/amd64 -f apps/web/Dockerfile.staging -t cykord-flask-parity:5be1f2c apps/web
```

Use the component context and matching Dockerfile-specific ignore file together. The 23 pins match the deployed runtime. The staging pool caps at four connections with zero overflow. The factory leaves other profiles unchanged. The renamed staging_api module avoids a desktop module collision.

37 tests passed with a synthetic CA. An isolated container with networking disabled ran the image's Gunicorn command against synthetic settings. The check verified the nine runtime files, UID 10001, health 200, 60 anonymous profile responses of 401, then 429 with Retry-After, a separate simulated client receiving 401 and continued health 200. The build downloaded wheels. Runtime testing used loopback only.

This verifies packaging and configuration. Before switching sources, verify the platform build context and ignore behavior, exact approved commit, private database TLS and grants, real ingress header handling and authenticated Keycloak flow. Existing deployment scripts still target the original branches. Do not repoint them as part of this local test.

## Local Keycloak candidate · 2026-12-31

The Dockerfile, launcher and realm import in deploy/keycloak match the deployed 6c80cb5 files byte for byte. The Docker ignore file limits build inputs. Run from the develop worktree with the web test environment active, Docker running, the pinned Keycloak 26.8.4 base available and local postgres:17 and python:3.13-slim-bookworm images.

```sh
python -m pytest -q apps/web/tests/test_keycloak_package.py apps/web/tests/test_deploy_staging_auth.py
docker build --network none --platform linux/amd64 -t cykord-keycloak-parity:5be1f2c deploy/keycloak
bash scripts/check_keycloak_image.sh
```

31 tests passed. The rehearsal creates an internal network with no published ports and a disposable PostgreSQL 17 store. A wrong DNS alias caused JDBC hostname verification to fail. The correct alias allowed encrypted sessions with the restricted schema role. Discovery returned the expected HTTPS issuer behind simulated forwarding headers. Missing PKCE produced a challenge error, S256 reached the login form and an unrelated callback was rejected. The user table was empty. The exit trap removes fixture containers and network, retaining the local image.

Before cutover verify the hosted ingress restrictions, existing MFA enrollment, operator scope, disabled bootstrap and complete desktop token exchange. These depend on hosted state. Never replace the existing realm with the empty import. Keep both deployment branches and current source checks intact pending approval.
