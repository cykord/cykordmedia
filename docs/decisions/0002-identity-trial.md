# ADR 0002 · Identity provider trial

**Local trial approved and installed 2026-12-30.** The owner also approved user-level SSL trust limited to the project certificate on 127.0.0.1. See the [runbook](../runbooks/KEYCLOAK.md). The owner separately approved [staging Keycloak](../runbooks/DIGITALOCEAN_STAGING.md#keycloak-deployment) at $25/month. Production provider selection remains open.

The local realm passed live PKCE, redirect, API audience and profile checks before and after container recreation. The administrator must enroll OTP on first use. The macOS native Keychain passed isolated save, restore and removal checks. Staging Keycloak is active with discovery, signing keys and desktop authorization request checks verified. The owner confirmed staging operator MFA, restricted user management and bootstrap disablement. The macOS staging browser exchange passed with local API token validation and ID-token rejection. The [hosted profile check](../../PROJECT_STATUS.md#synthetic-profile-mapping) also passed with the expected access decisions and audit event. The macOS staging desktop restored the hosted profile from Keychain in a new process, then removed the credential and reopened signed out. Browser SSO is separate. The owner confirmed a fresh local administrator MFA login. Interactive Windows testing remains open.

The [Phase 01 review](../PHASE_01_REVIEW.md) verified application-level disabled-user denial for existing sessions and bearer tokens. Synthetic signing keys passed after explicit key-set refresh. The [live trial](../../PROJECT_STATUS.md#local-identity-security-verification) observed 30.1 seconds to discover the new signing key. Provider disablement blocked new login and refresh. Immediate denial of an issued JWT requires application deactivation. The provider decision is unchanged.

## Recommendation

Evaluate Keycloak in an isolated local Docker environment using synthetic staff identities. Keep the application database responsible for active status, roles, client grants and audit history. The desktop needs a public client with authorization code and S256 PKCE. The API needs a distinct audience on access tokens. Require MFA enrollment and verification for privileged accounts. The [Keycloak administration guide](https://www.keycloak.org/docs/latest/server_admin/) describes these controls, including client policies, audience mappers and OTP flows.

This trial fits the existing Docker workflow without creating a paid account. The [Keycloak Docker quickstart](https://www.keycloak.org/getting-started/getting-started-docker) is for development. Self-hosting beyond the trial adds patching, certificate renewal, monitoring, high availability and recovery duties. Estimate those costs and assign an operator before choosing a production provider.

If managed operations are preferred, compare Auth0 under the same redirect, MFA and isolation tests. Its [pricing page](https://auth0.com/pricing) lists Pro MFA and separate development and production environments under Essentials. Confirm plan entitlement and cost before depending on them. No subscription is proposed for the trial.

## Evidence required after approval

1. Configure a dedicated realm over locally trusted HTTPS, separate API audience and desktop client. Register the IPv4 loopback callback with ephemeral ports and the exact /callback path. Test enforcement on the selected version. Avoid wildcard hosts. Follow [RFC 8252](https://www.rfc-editor.org/rfc/rfc8252.html).
2. Disable password and implicit grants for the desktop. Enforce PKCE S256. Map the API audience only into access tokens. Prove a client ID token cannot be used at the API. The desktop currently uses OAuth access tokens only. Portal OIDC and ID token validation are separate work.
3. Verify MFA, active and disabled users, absent roles, expired tokens and key rotation. Exercise the system browser and native credential store on macOS and Windows. Check that credentials never enter logs, files or crash reports.
4. Test sign-out separately at the desktop, provider and API. Local credential removal does not invalidate a previously issued bearer token or close browser SSO. Decide short access lifetimes, revocation and session termination policy before release.
5. Record sanitized outcomes, operating cost and failure recovery. Seek independent approval for hosted staging and production.
