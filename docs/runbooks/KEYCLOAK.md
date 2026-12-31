# Local Keycloak

This installation is for synthetic data only. Keycloak 26.8.4 runs separately from the PostgreSQL Compose project. It binds only [HTTPS on 127.0.0.1](https://127.0.0.1:8443/admin/) and stores its development H2 database in the cykord-identity_identity_data volume. The Cykord API uses the existing local PostgreSQL development database. No external tenant or paid service is involved.

## Use the existing installation

From the repository root, check `sh scripts/keycloak.sh ps`. If needed, run `docker compose up -d db` and `sh scripts/keycloak.sh up`. Wait for [realm discovery](https://127.0.0.1:8443/realms/cykord-local/.well-known/openid-configuration) to respond. Check `curl -fsS http://127.0.0.1:5187/api/v1/health` before starting another API process.

| Task | Command |
|---|---|
| Start the Keycloak-enabled local API if stopped | `sh scripts/keycloak.sh api` |
| Run the desktop in another terminal | `sh scripts/keycloak.sh desktop` |
| Verify the live synthetic sign-in against this API | `sh scripts/keycloak.sh check` |
| Stop only Keycloak | `sh scripts/keycloak.sh stop` |

Use the desktop **Sign in** button. The browser should open the cykord-local realm. The demo username is **studio-demo**. Its generated password is the DEMO_PASSWORD value in .local/keycloak/demo.env. On macOS, copy just the value to your clipboard with the following command, paste it at the local sign-in page, then clear the clipboard. Do not share these files.

```sh
sed -n 's/^DEMO_PASSWORD=//p' .local/keycloak/demo.env | tr -d '\n' | pbcopy
```

The desktop shows Studio Demo after GET /api/v1/users/me succeeds. Local sign-out removes the saved token. Provider cookies can survive sign-out. Use a private browser session or end the provider session when testing a different identity. The desktop uses the system browser, PKCE S256 and an ephemeral 127.0.0.1 port on /callback. Direct password grants and implicit flow are disabled for cykord-desktop. The cykord-api audience applies only to access tokens. Access tokens last five minutes.

## Verify desktop sessions

With the Keycloak-enabled API running, use either check from the repository root. Both checks operate on the synthetic user and a unique temporary Keychain entry. The normal desktop credential is left alone. Avoid saving the demo password in the browser.

```sh
# Run with a local HTTPS form submission in place of the system browser.
QT_QPA_PLATFORM=offscreen sh scripts/keycloak.sh desktop-check

# Open the system browser and complete sign-in within two minutes.
INTERACTIVE_CHECK=1 sh scripts/keycloak.sh desktop-check
```

The interactive check suggests studio-demo via login_hint. Use the newest tab within two minutes. If it expires, close that tab and start a fresh check. Paste the demo password value only. Never use the administrator password for this check.

The check starts the Qt application, requests authorization, receives the code on a random loopback port, restores Studio Demo in a second window and signs out. It verifies that the native credential is gone and a third window opens signed out. The temporary credential is also removed during normal error cleanup. Closing the browser does not revoke a token already issued.

If the API rejects a restored token, the desktop clears it and offers **Sign in**. If verification fails because the service is unavailable, the credential remains available for **Retry verification** or **Sign out locally**.

## Administration and recovery

Use **local-admin** only at the [master administration console](https://127.0.0.1:8443/admin/master/console/). The generated bootstrap password is in .local/keycloak/admin.env under LOCAL_KC_ADMIN_PASSWORD. Enroll an authenticator when prompted and protect the enrollment secret. Complete this yourself. The demo account has no admin rights. For ongoing administration, create and verify a separate MFA-protected administrator before retiring the temporary account. Do not reuse these credentials elsewhere.

The certificate for this installation expires June 28, 2027 UTC. The application reads its public certificate directly. The macOS login keychain also trusts this certificate specifically for SSL at 127.0.0.1. To retire this trust, use `security remove-trusted-cert .local/keycloak/tls/localhost.pem` before removing the file. Renew before expiry with a fresh certificate and key, review the new fingerprint, authorize the replacement trust and restart the services. Never disable verification.

The .local/keycloak directory is private and Git-ignored. It contains credentials, the import file, private key and launch settings. Keep it with the corresponding persistent volume. Docker users can inspect container settings. Do not publish rendered configuration, URLs containing login codes or logs with secrets. Restarting skips an existing realm. Editing the import file does not change an existing realm. Avoid deleting the volume, regenerating credentials or re-running bootstrap actions as a troubleshooting step.

## Reproduce on a new development machine only

First follow [local setup](LOCAL.md), including migrations. Install both environments' current requirements. The following steps create a new identity, password and certificate. They are already complete on this Mac.

```sh
.venv-web/bin/python scripts/keycloak_setup.py
sh scripts/keycloak.sh up
# Wait for startup before the one-time enrollment policy step.
studio-env/bin/python scripts/keycloak_admin.py
sh scripts/keycloak.sh link
```

Review the public certificate before granting browser trust. On this Mac, the approved command was scoped to the user and the local IP.

```sh
security add-trusted-cert -r trustRoot -p ssl -s 127.0.0.1 -k "$HOME/Library/Keychains/login.keychain-db" .local/keycloak/tls/localhost.pem
security verify-cert -c .local/keycloak/tls/localhost.pem -p ssl -s 127.0.0.1
```

Run the API and check commands above. The automated check submits the synthetic login form over verified HTTPS, exchanges a real code, rejects a missing PKCE challenge and an unrelated redirect, checks anonymous and ID-token denial, and verifies the API profile. It does not automate the system browser, enroll MFA or access the native credential store.

Configuration references include [Keycloak TLS](https://www.keycloak.org/server/enabletls) and [realm import](https://www.keycloak.org/server/importExport).

## Isolated login and key rotation trial

Run `sh scripts/keycloak_trial.sh` from the repository root with Docker running, the web virtual environment installed and the existing Keycloak 26.8.4 and PostgreSQL 17 images available. This uses random loopback ports, temporary credentials, a separate TLS certificate, an in-memory realm and a disposable PostgreSQL cluster. No browser trust change is needed. The script stops its own containers and removes its temporary certificate directory on exit.

The trial obtains real authorization codes with S256 and calls the Flask profile endpoint in process. Expect 403 without a role, 200 with read-self permission and 401 for an ID token. During signing-key rollover the new token can briefly return 401 while the verifier's refresh cooldown is active. The same verifier must accept both keys during overlap, reject the expired token, observe the old key leaving the provider key set and accept a fresh login. The trial uses a short token lifetime. Keep the old verification key published through the lifetime of outstanding valid tokens in a planned rotation. See [Keycloak realm keys](https://www.keycloak.org/docs/latest/server_admin/index.html#_realm_keys).

For immediate offboarding, disable the application's identity first and revoke its application sessions. Disable the matching Keycloak account and end its sessions. Verify denial of existing bearer and browser access as well as new login and refresh. Record the actor, target, time and outcome without tokens. Provider disablement alone leaves offline JWT verification possible until expiry. Re-enabling an application identity too soon can restore access with an old token. Keep it disabled until existing tokens expire and confirm session revocation before restoring access. Use reviewed administrative controls only.

For local administrator MFA evidence, sign in at the master console, complete enrollment and sign out. Start a fresh sign-in and verify a new authenticator code is required and accepted. Record only the outcome. Keep the QR image, enrollment secret and codes private.
