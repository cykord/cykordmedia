"""Create one DigitalOcean staging auth service. Run interactively from the repo root."""

import ipaddress
import json
import os
import re
import ssl
import subprocess
import sys
import time
import warnings
from functools import cache
from getpass import GetPassWarning, getpass
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, OpenerDirector, Request, build_opener

import psycopg
from botocore.httpsession import get_cert_path

APP = "cykord-staging-auth"
PROJECT = "cykordmedia-staging"
BRANCH = "deploy/keycloak-staging"
COMMIT = "6c80cb57f524e75b476e83d203922217e57126f8"
REPO = "https://github.com/cykord/cykordmedia.git"
DB = "keycloak_staging"
ROLE = "keycloak_app"
REALM = "/realms/cykord-staging"
API = "https://api.digitalocean.com/v2/"
HOST = re.compile(r"cykord-staging-pg(?:-[a-z0-9-]+)?(?:\.[a-z0-9-]+)*\.db\.ondigitalocean\.com")


class Stop(Exception):
    pass


def check(ok: object, message: str) -> None:
    if not ok:
        raise Stop(message)


TARGET_FILE = Path(__file__).resolve().parents[1] / ".local/staging/targets.json"
TARGET_DIGEST = "6b3afd4f4a1ca573329705916eed97f08fe9534e63a6cb99c570d90bd1dde31d"


class Targets(NamedTuple):
    project: str
    vpc: str
    auth: str
    network: str


@cache
def targets() -> Targets:
    """Load only the reviewed staging inventory, once per launcher process."""
    try:
        raw = json.loads(TARGET_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Stop("Missing or invalid staging targets file.") from None
    digest = sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    check(digest == TARGET_DIGEST, "Staging targets differ from the approved inventory.")
    return Targets(**raw)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def https_opener() -> OpenerDirector:
    """Use the same public CA bundle as the storage check, separate from the DB CA."""
    context = ssl.create_default_context(cafile=get_cert_path(True))
    return build_opener(NoRedirect, HTTPSHandler(context=context))


def api(path: str, token: str, data: dict | None = None) -> dict:
    req = Request(
        API + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    try:
        with https_opener().open(req, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code == 403 and path == "apps" and data and data.get("project_id"):
            raise Stop(
                "HTTP 403 creating the staging app. Check the Terminal token for app:create, "
                "project:assign_resource and project:update. If already granted, check team "
                "permissions and account restrictions. Inspect App Platform before retrying."
            ) from None
        if exc.code not in (400, 422) or path not in ("apps/propose", "apps"):
            raise
        try:
            detail = json.loads(exc.read(16384))
        except (ValueError, UnicodeError):
            detail = {}
        message = detail.get("message", "") if isinstance(detail, dict) else ""
        message = message if isinstance(message, str) else ""
        if path == "apps/propose":
            # This request contains only the public build and placeholder values.
            safe = " ".join(message.replace(token, "[redacted]").split())[:450]
            safe = re.sub(r"[a-z0-9_-]{24,}", "[identifier]", safe, flags=re.I)
            raise ProposalError(f"HTTP {exc.code} validation: {safe or 'no message'}") from None
        # Never echo any server text from a request with real secrets.
        fields = (
            "project_id",
            "vpc",
            "region",
            "ingress",
            "prefix",
            "health_check",
            "port",
            "instance_size_slug",
            "git",
            "branch",
            "dockerfile_path",
            "envs",
            "name",
            "quota",
            "limit",
            "billing",
            "account",
            "payment",
        )
        hints = ", ".join(f for f in fields if f in message.lower()) or "unspecified field"
        raise Stop(
            f"HTTP {exc.code} during app creation ({hints}). Check App Platform before retrying."
        ) from None


class MissingApps(Stop):
    pass


def items(key: str, token: str) -> list[dict]:
    result = []
    required = {"projects": ("name", "id"), "vpcs": ("name", "region"), "apps": ()}
    print(f"Checking DigitalOcean {key}...", flush=True)
    for page in range(1, 101):
        response = api(f"{key}?per_page=100&page={page}", token)
        check(isinstance(response, dict), f"Invalid {key} response")
        total = (response.get("meta") or {}).get("total")
        rows = response.get(key)
        if rows is None and type(total) is int and total == 0 and page == 1:
            rows = []
        if key == "apps" and rows is None and total is None and page == 1:
            raise MissingApps("Missing apps list. No creation attempted.")
        check(isinstance(rows, list), f"Missing {key} list. No creation attempted.")
        for row in rows:
            check(isinstance(row, dict), f"Malformed {key} entry")
            for field in required[key]:
                check(row.get(field), f"Missing {key} field: {field}")
            if key == "apps":
                name = (row.get("spec") or {}).get("name") or row.get("name")
                check(isinstance(name, str) and name.strip(), "Missing apps field: spec.name")
                if not row.get("spec"):
                    row = {**row, "spec": {"name": name}}
                check(
                    (row["spec"].get("name") == name and row.get("name", name) == name),
                    "Inconsistent apps entry",
                )
            result.append(row)
        if not ((response.get("links") or {}).get("pages") or {}).get("next"):
            check(
                total is None or (type(total) is int and total == len(result)),
                f"Incomplete {key} listing. No creation attempted.",
            )
            return result
    raise Stop("Incomplete account listing")


def inventory(project: str, token: str) -> list[dict]:
    try:
        return items("apps", token)
    except MissingApps:
        print("App list omitted. Cross-checking staging project resources.", flush=True)
        check(re.fullmatch(r"[a-f0-9-]{36}", project), "Invalid project ID")
        response = api(f"projects/{project}/resources?per_page=200", token)
        resources = response.get("resources")
        total = (response.get("meta") or {}).get("total")
        check(
            isinstance(resources, list)
            and type(total) is int
            and total == len(resources)
            and not ((response.get("links") or {}).get("pages") or {}).get("next"),
            "Incomplete project resources. No creation attempted.",
        )
        for resource in resources:
            urn = resource.get("urn") if isinstance(resource, dict) else None
            check(
                isinstance(urn, str) and urn.startswith("do:") and not urn.startswith("do:app"),
                "Existing app or unknown resource. No creation attempted.",
            )
        return []


def app_response(response: dict, step: str) -> dict:
    app = response.get("app")
    check(
        isinstance(app, dict) and app.get("id"),
        f"Missing app.id during {step}. Check App Platform before retrying.",
    )
    return app


def spec(vpc: str, host: str, pem: str, password: str) -> dict:
    check(HOST.fullmatch(host), "Unexpected database hostname")

    def env(key, value, kind="GENERAL"):
        return dict(key=key, value=value, type=kind, scope="RUN_TIME")

    service = dict(
        name="keycloak",
        instance_count=1,
        instance_size_slug="apps-s-1vcpu-2gb",
        git=dict(repo_clone_url=REPO, branch=BRANCH),
        dockerfile_path="Dockerfile",
        http_port=8080,
        health_check=dict(
            port=9000,
            http_path="/health/ready",
            initial_delay_seconds=25,
            period_seconds=10,
            timeout_seconds=5,
            failure_threshold=30,
        ),
        envs=[
            env("KC_HOSTNAME", "${APP_URL}"),
            env("PG_PRIVATE_HOST", "private-" + host),
            env("PG_CA_PEM", pem, "SECRET"),
            env("KC_DB_PASSWORD", password, "SECRET"),
        ],
    )
    rules = [
        dict(
            match={"path": {"prefix": path}},
            component=dict(name="keycloak", preserve_path_prefix=True),
        )
        for path in [REALM + "/", "/resources/"]
    ]
    return dict(
        name=APP,
        region="nyc",
        vpc={"id": vpc},
        services=[service],
        ingress={"rules": rules},
    )


class ProposalError(Stop):
    pass


def validate_plan(vpc: str, token: str) -> dict:
    """Validate a non-sensitive request before accessing PostgreSQL or creating an app."""
    plan = spec(
        vpc, "cykord-staging-pg-preview.db.ondigitalocean.com", "placeholder", "placeholder"
    )
    print("Validating Keycloak configuration and cost with DigitalOcean...", flush=True)
    for attempt in range(3):
        try:
            quote = api("apps/propose", token, {"spec": plan})
            break
        except ProposalError as exc:
            reason = str(exc).lower()
            health = plan["services"][0]["health_check"]
            paths = [rule["match"]["path"] for rule in plan["ingress"]["rules"]]
            if (
                attempt < 2
                and health.get("port") == 9000
                and ("health_check.port" in reason or "health check port" in reason)
            ):
                # Tested HTTP discovery on the existing service port. Do not publish 9000.
                del health["port"]
                health["http_path"] = REALM + "/.well-known/openid-configuration"
                print("Revalidating with realm discovery as the readiness probe.")
            elif attempt < 2 and "trailing slash" in reason and paths[0]["prefix"].endswith("/"):
                for path in paths:
                    path["prefix"] = path["prefix"].rstrip("/")
                print("Revalidating normalized ingress prefixes.")
            else:
                raise
    cost = quote.get("app_cost")
    check(type(cost) in (int, float) and 0 < cost <= 25, "Missing or out-of-budget app quote")
    check(quote.get("app_name_available") is not False, "App name unavailable. Check inventory.")
    print(f"Validated monthly app price: USD {cost:.2f}", flush=True)
    return plan


def prepare(host: str, ca: Path, password: str, admin_password: str) -> None:
    options = dict(
        host=host,
        port=25060,
        dbname=DB,
        sslmode="verify-full",
        sslrootcert=str(ca),
        gssencmode="disable",
        connect_timeout=10,
        options="-c search_path=pg_catalog -c lock_timeout=3000 -c statement_timeout=10000",
    )
    with (
        psycopg.connect(**options, user=ROLE, password=password) as runtime,
        psycopg.connect(**options, user="doadmin", password=admin_password) as admin,
    ):
        for conn, user in [(runtime, ROLE), (admin, "doadmin")]:
            check(
                conn.pgconn.ssl_in_use
                and conn.info.server_version // 10000 == 17
                and conn.execute("SELECT current_database(), current_user, session_user").fetchone()
                == (DB, user, user),
                "Unexpected connection",
            )
        check(
            runtime.execute("""
            SELECT NOT has_database_privilege('cykord_staging','CONNECT')
             AND NOT has_database_privilege('defaultdb','CONNECT')
             AND NOT has_database_privilege(current_database(),'CREATE')
             AND NOT has_schema_privilege('public','CREATE')
             AND NOT has_database_privilege('cykord_app',current_database(),'CONNECT')
             AND NOT has_database_privilege('cykord_migrator',current_database(),'CONNECT')
             AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user
                AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
             AND NOT EXISTS (SELECT FROM pg_namespace WHERE nspname IN ('identity','system')
                OR (nspname <> 'keycloak' AND has_schema_privilege(oid,'CREATE')))
        """).fetchone()
            == (True,),
            "Database isolation differs from baseline",
        )
        existing = admin.execute("""
            SELECT nspowner='doadmin'::regrole FROM pg_namespace WHERE nspname='keycloak'
        """).fetchone()
        if existing is None:
            admin.execute("CREATE SCHEMA keycloak")
            admin.execute("REVOKE ALL ON SCHEMA keycloak FROM PUBLIC")
            admin.execute("GRANT USAGE, CREATE ON SCHEMA keycloak TO keycloak_app")
        else:
            check(existing == (True,), "Existing schema owner differs")
        check(
            admin.execute("""
            SELECT has_schema_privilege('keycloak_app','keycloak','USAGE')
             AND has_schema_privilege('keycloak_app','keycloak','CREATE')
             AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='keycloak'::regnamespace)
             AND NOT EXISTS (SELECT FROM pg_namespace n, LATERAL aclexplode(n.nspacl) a
                WHERE n.nspname='keycloak' AND a.grantee NOT IN
                ('doadmin'::regrole,'keycloak_app'::regrole))
        """).fetchone()
            == (True,),
            "Unexpected existing Keycloak grants or objects",
        )


def source() -> None:
    result = subprocess.run(
        ["git", "ls-remote", REPO, "refs/heads/" + BRANCH],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    check(
        result.returncode == 0 and result.stdout.split() == [COMMIT, "refs/heads/" + BRANCH],
        "Reviewed deployment commit is not visible on GitHub. No creation attempted.",
    )


def verify(url: str) -> None:
    check(
        re.fullmatch(r"https://cykord-staging-auth-[a-z0-9-]+\.ondigitalocean\.app", url),
        "Unexpected application URL",
    )
    opener = https_opener()
    with opener.open(url + REALM + "/.well-known/openid-configuration", timeout=15) as response:
        check(json.load(response).get("issuer") == url + REALM, "Wrong issuer")
    for path in ["/admin/", "/realms/master/.well-known/openid-configuration", "/health/ready"]:
        try:
            opener.open(url + path, timeout=15).close()
        except HTTPError as exc:
            if exc.code in (403, 404):
                continue
        raise Stop("Unexpected public management or master route. Review ingress immediately.")
    print("Discovery verified and management routes blocked.", url + REALM)


def private_ips(app: dict) -> list[ipaddress.IPv4Address]:
    """Accept DigitalOcean's VPC records and older single-address strings."""
    vpc = app.get("vpc")
    if vpc is None:
        return []
    check(isinstance(vpc, dict), "Invalid VPC response. Inspect Networking.")
    entries = vpc.get("egress_ips")
    if entries is None:
        return []
    check(isinstance(entries, list), "Invalid private IP list. Inspect Networking.")
    result = []
    for record in entries:
        address = record.get("ip") if isinstance(record, dict) else record
        check(isinstance(address, str), "Missing private IP. Inspect Networking.")
        try:
            ip = ipaddress.IPv4Address(address.removesuffix("/32"))
        except ValueError:
            raise Stop("Invalid private IP. Inspect Networking.") from None
        check(ip in ipaddress.ip_network(targets().network), "Unexpected private address.")
        result.append(ip)
    return result


def monitor(app: dict, token: str) -> None:
    shown = set()
    for _ in range(100):
        for ip in private_ips(app):
            if ip not in shown:
                print(
                    "Add only this private IP to cluster Network Access now:",
                    str(ip) + "/32",
                    flush=True,
                )
                shown.add(ip)
        deployment = app.get("in_progress_deployment") or app.get("active_deployment") or {}
        if deployment.get("phase") == "ACTIVE":
            check(app.get("default_ingress"), "Active app missing default_ingress")
            verify("https://" + app["default_ingress"].removeprefix("https://").rstrip("/"))
            return
        if (
            app.get("last_deployment_active_at") is None
            and app.get("last_deployment_phase") == "ERROR"
        ):
            raise Stop("Deployment failed. Inspect the existing app.")
        time.sleep(8)
        app = app_response(api("apps/" + app["id"], token), "monitoring")
    raise Stop("Check the existing deployment in App Platform. Do not create a second app.")


def main() -> None:
    check(sys.stdin.isatty(), "Use an interactive terminal")
    warnings.simplefilter("error", GetPassWarning)
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    targets()
    source()
    print("Creating in cykordmedia-staging requires project:assign_resource and project:update.")
    token = getpass("Temporary DigitalOcean token (hidden): ").strip()
    check(token, "Missing token")
    projects = [p for p in items("projects", token) if p["name"] == PROJECT]
    networks = [
        v for v in items("vpcs", token) if v["region"] == "nyc1" and v["name"] == "default-nyc1"
    ]
    check(len(projects) == len(networks) == 1, "Staging project or VPC missing or ambiguous")
    check(networks[0].get("ip_range") == targets().network, "Unexpected staging network")
    check(networks[0].get("id") == targets().vpc, "Unexpected VPC")
    check(projects[0].get("id") == targets().project, "Unexpected project")
    project = projects[0]["id"]
    existing = [a for a in inventory(project, token) if a["spec"]["name"] == APP]
    if existing:
        check(len(existing) == 1 and existing[0].get("project_id") == project, "Conflicting app")
        print("App exists. Monitoring only.")
        monitor(existing[0], token)
        return
    plan = validate_plan(networks[0]["id"], token)
    host = input("Direct public hostname for cykord-staging-pg (port 25060): ").strip().lower()
    check(HOST.fullmatch(host), "Wrong public hostname")
    ca = (
        Path(
            input("CA path [~/Downloads/ca-certificate.crt]: ").strip()
            or "~/Downloads/ca-certificate.crt"
        )
        .expanduser()
        .resolve()
    )
    pem = ca.read_text().strip()
    check(
        pem.startswith("-----BEGIN CERTIFICATE-----")
        and pem.endswith("-----END CERTIFICATE-----")
        and "PRIVATE KEY" not in pem
        and ssl.create_default_context(cafile=str(ca)).cert_store_stats()["x509_ca"],
        "Invalid cluster CA",
    )
    password = getpass("keycloak_app password (hidden): ")
    admin = getpass("doadmin password for schema setup only (hidden): ")
    check(password and admin and password != admin, "Distinct credentials required")
    plan["services"][0]["envs"] = spec(networks[0]["id"], host, pem, password)["services"][0][
        "envs"
    ]
    body = {"project_id": project, "spec": plan}
    source()
    check(
        not any(a["spec"]["name"] == APP for a in inventory(project, token)),
        "App appeared during setup. No creation attempted.",
    )
    prepare(host, ca, password, admin)
    del admin
    print("Dedicated keycloak schema ready. Creating one NYC 2 GiB auth service.", flush=True)
    app = app_response(api("apps", token, body), "creation")
    print("Creation accepted. Monitor App Platform > Networking for the private IP.", flush=True)
    monitor(app, token)


if __name__ == "__main__":
    try:
        main()
    except Stop as exc:
        sys.exit(str(exc))
    except HTTPError as exc:
        sys.exit(f"HTTP {exc.code}. Check scopes and existing app status before retrying.")
    except URLError as exc:
        sys.exit(
            f"HTTPS request failed ({type(exc.reason).__name__}). "
            "Check App Platform status before retrying."
        )
    except KeyError as exc:
        import traceback

        frames = traceback.extract_tb(exc.__traceback__)
        line = next((f.lineno for f in reversed(frames) if f.filename == __file__), 0)
        sys.exit(
            f"Missing field at deployment script line {line}. Check app status before retrying."
        )
    except (Exception, KeyboardInterrupt) as exc:
        sys.exit(
            f"Stopped ({type(exc).__name__}, SQLSTATE {getattr(exc, 'sqlstate', None)}). "
            "Inspect app status before retrying. No automatic deletion."
        )
