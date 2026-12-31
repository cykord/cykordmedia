"""Single-instance staging launch. Run with python -m scripts.deploy_staging_api."""

import os
import ssl
import subprocess
import sys
import time
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote

import psycopg

from scripts import deploy_staging_auth as do

APP = "cykord-staging-api"
BRANCH = "deploy/flask-staging"
COMMIT = "501b53a8745a990fd14ded808a9bfb1deffa1c11"
SIZE = "apps-s-1vcpu-1gb-fixed"


def source() -> None:
    ref = "refs/heads/" + BRANCH
    result = subprocess.run(
        ["git", "ls-remote", do.REPO, ref],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    do.check(
        result.returncode == 0 and result.stdout.split() == [COMMIT, ref], "Unreviewed branch head."
    )


def host_from_auth(auth: dict) -> str:
    spec = auth["spec"]
    do.check(
        auth["project_id"] == do.targets().project
        and spec["name"] == do.APP
        and spec["vpc"]["id"] == do.targets().vpc,
        "Unexpected auth deployment.",
    )
    (host,) = [
        e["value"]
        for s in spec["services"]
        if s["name"] == "keycloak"
        for e in s["envs"]
        if e["key"] == "PG_PRIVATE_HOST"
    ]
    do.check(
        host.startswith("private-") and do.HOST.fullmatch(host[8:]), "Unexpected database host."
    )
    return host


def spec(host: str, password: str, ca: str) -> dict:
    do.check(
        host.startswith("private-") and do.HOST.fullmatch(host[8:]),
        "Expected private staging host.",
    )
    url = f"postgresql://cykord_app:{quote(password, safe='')}@{host}:25060/cykord_staging"
    return dict(
        name=APP,
        region="nyc",
        vpc={"id": do.targets().vpc},
        services=[
            dict(
                name="api",
                instance_count=1,
                instance_size_slug=SIZE,
                git=dict(repo_clone_url=do.REPO, branch=BRANCH),
                dockerfile_path="Dockerfile",
                http_port=8080,
                health_check=dict(
                    http_path="/api/v1/health",
                    initial_delay_seconds=10,
                    period_seconds=10,
                    timeout_seconds=5,
                    failure_threshold=10,
                ),
                envs=[
                    dict(key=k, value=v, type="SECRET", scope="RUN_TIME")
                    for k, v in (("PG_PRIVATE_URL", url), ("PG_CA_PEM", ca))
                ],
            )
        ],
        ingress={
            "rules": [
                {
                    "match": {"path": {"prefix": "/api/v1"}},
                    "component": {"name": "api", "preserve_path_prefix": True},
                }
            ]
        },
    )


def inventory(token: str) -> list[dict]:
    apps = do.inventory(do.targets().project, token)
    do.check(
        any(a.get("id") == do.targets().auth for a in apps),
        "Existing Keycloak app not visible. Verify team.",
    )
    return [a for a in apps if a["spec"]["name"] == APP]


def validate(token: str) -> None:
    preview = spec(
        "private-cykord-staging-pg-preview.db.ondigitalocean.com", "placeholder", "placeholder"
    )
    result = do.api("apps/propose", token, {"spec": preview})
    cost = result.get("app_cost")
    do.check(type(cost) in (float, int) and 0 < cost <= 10, "Missing or excessive monthly quote.")
    do.check(result.get("app_name_available") is not False, "App name unavailable.")
    print(f"Validated one fixed instance at USD {cost:.2f}/month.")


def monitor(app: dict, token: str) -> None:
    shown = set()
    for _ in range(90):
        do.check(
            app["project_id"] == do.targets().project and app["spec"]["name"] == APP,
            "App mismatch.",
        )
        for ip in do.private_ips(app):
            if ip not in shown:
                print(
                    f"Add {ip}/32 to cykord-staging-pg Network Access. Keep prior rules.",
                    flush=True,
                )
                shown.add(ip)
        if (app.get("active_deployment") or {}).get("phase") == "ACTIVE":
            print("API active. Verify Networking and run python staging.py in the API console.")
            return
        if app.get("last_deployment_phase") == "ERROR":
            raise do.Stop("Deployment failed. Inspect the existing app.")
        time.sleep(8)
        app = do.app_response(do.api("apps/" + app["id"], token), "status")
    raise do.Stop("Check the existing app in App Platform.")


def main() -> None:
    do.check(sys.stdin.isatty(), "Use an interactive Terminal.")
    warnings.simplefilter("error", GetPassWarning)
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    do.targets()
    source()
    token = getpass("Staging team DigitalOcean token (hidden): ").strip()
    do.check(token, "Token missing.")
    existing = inventory(token)
    if existing:
        (app,) = existing
        print("Existing app. Monitoring only.")
        return monitor(app, token)
    host = host_from_auth(
        do.app_response(do.api("apps/" + do.targets().auth, token), "auth inventory")
    )
    validate(token)
    ca = Path.home() / "Downloads" / "ca-certificate.crt"
    pem = ca.read_text().strip()
    do.check(
        pem.startswith("-----BEGIN CERTIFICATE-----")
        and pem.endswith("-----END CERTIFICATE-----")
        and "PRIVATE KEY" not in pem
        and ssl.create_default_context(cafile=str(ca)).cert_store_stats()["x509_ca"],
        "Invalid CA.",
    )
    password = getpass("cykord_app database password (hidden): ")
    do.check(password and password != token, "Missing or reused password.")
    with psycopg.connect(
        host=host[8:],
        port=25060,
        user="cykord_app",
        password=password,
        dbname="cykord_staging",
        sslmode="verify-full",
        sslrootcert=str(ca),
        gssencmode="disable",
        connect_timeout=8,
    ) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SELECT id FROM identity.users LIMIT 0")
    source()
    do.check(not inventory(token), "Existing API detected. Stopped.")
    print("Verified database access. Creating one staging API.", flush=True)
    response = do.api(
        "apps", token, {"project_id": do.targets().project, "spec": spec(host, password, pem)}
    )
    print("Creation accepted. Check the API Networking tab for its private IP.", flush=True)
    monitor(do.app_response(response, "creation"), token)


if __name__ == "__main__":
    try:
        main()
    except do.Stop as exc:
        sys.exit(str(exc))
    except HTTPError as exc:
        sys.exit(f"HTTP {exc.code}. Inspect existing apps before retrying.")
    except Exception as exc:
        sys.exit(f"Stopped ({type(exc).__name__}). Inspect App Platform before retrying.")
