"""Require OTP setup on first interactive use of this local bootstrap administrator."""

import ssl
from pathlib import Path

import httpx


def main() -> None:
    local = Path(__file__).resolve().parents[1] / ".local/keycloak"
    password = (local / "admin.env").read_text().strip().split("=", 1)[1]
    context = ssl.create_default_context(cafile=str(local / "tls/localhost.pem"))
    with httpx.Client(base_url="https://127.0.0.1:8443", verify=context, trust_env=False) as client:
        auth = client.post(
            "/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": "local-admin",
                "password": password,
            },
        )
        if auth.status_code != 200:
            raise SystemExit("Bootstrap access unavailable. Check enrollment in the local console.")
        client.headers["Authorization"] = "Bearer " + auth.json()["access_token"]
        users = "/admin/realms/master/users"
        result = client.get(users, params={"username": "local-admin", "exact": "true"})
        result.raise_for_status()
        (admin,) = result.json()
        path = users + "/" + admin["id"]
        actions = set(admin.get("requiredActions", []))
        actions.add("CONFIGURE_TOTP")
        client.put(path, json={"requiredActions": sorted(actions)}).raise_for_status()
        if "CONFIGURE_TOTP" not in client.get(path).raise_for_status().json()["requiredActions"]:
            raise SystemExit("OTP enrollment requirement was not saved")
        client.post(path + "/logout").raise_for_status()
        print("Verified administrator OTP enrollment requirement. Bootstrap session ended.")


if __name__ == "__main__":
    main()
