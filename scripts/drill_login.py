"""Desktop PKCE helper. Return only to the parent's anonymous pipe."""

import json
import os
import ssl
import stat
import sys
from threading import Event


def main() -> None:
    import httpx

    from apps.desktop.account import Provider, authorize
    from scripts.staging_login import CLIENT, OIDC, ROOT

    if (
        sys.stdout.isatty()
        or not stat.S_ISFIFO(os.fstat(1).st_mode)
        or sys.argv[1:] not in (["source"], ["copy"])
    ):
        sys.exit("Run through the managed drill only.")
    local = sys.argv[1] == "copy"
    endpoint = (
        "https://127.0.0.1:9443/realms/cykord-staging/protocol/openid-connect/" if local else OIDC
    )
    ca = ROOT / ".local/keycloak/tls/localhost.pem"
    provider = Provider(
        CLIENT,
        endpoint + "auth?prompt=login&login_hint=studio-demo",
        endpoint + "token",
        "openid profile",
    )
    code, redirect, verifier = authorize(provider, Event())
    with httpx.Client(
        verify=ssl.create_default_context(cafile=str(ca)) if local else True,
        trust_env=False,
        timeout=15,
    ) as http:
        result = (
            http.post(
                provider.token,
                data=dict(
                    client_id=CLIENT,
                    grant_type="authorization_code",
                    redirect_uri=redirect,
                    code=code,
                    code_verifier=verifier,
                ),
            )
            .raise_for_status()
            .json()
        )
    print(json.dumps({k: result[k] for k in ("access_token", "id_token")}))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Browser check stopped ({type(exc).__name__})")
