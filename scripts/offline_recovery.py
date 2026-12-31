"""Orchestrate disposable services with one loopback-only Docker network namespace."""

import os
import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4

from scripts import keycloak_setup

ROOT = Path(__file__).resolve().parents[1]
FLASK = "501b53a8745a990fd14ded808a9bfb1deffa1c11"
KC = "quay.io/keycloak/keycloak:26.8.4"
PG = "postgres:17"
WEB = "cykord-flask-rehearsal:latest"


def docker(*args: str, env=None) -> str:
    return subprocess.check_output(["docker", *args], text=True, env=env).strip()


def stage(path: Path) -> None:
    """Allowlist files. Never mount the checkout or credentials."""
    (path / "scripts").mkdir()
    for module in (
        "recovery_fixture",
        "keycloak_trial",
        "keycloak_setup",
        "staging_identity",
        "staging_login",
        "staging_profile",
        "staging_recovery",
        "deploy_staging_auth",
    ):
        shutil.copyfile(ROOT / f"scripts/{module}.py", path / f"scripts/{module}.py")
    shutil.copytree(
        ROOT / "apps/web/migrations",
        path / "apps/web/migrations",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for module in ("alembic", "mako"):
        shutil.copytree(
            Path(__import__(module).__file__).parent,
            path / module,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    for file in subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", FLASK, "app"], cwd=ROOT, text=True
    ).splitlines():
        out = path / file
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_bytes(subprocess.check_output(["git", "show", f"{FLASK}:{file}"], cwd=ROOT))
    if not (path / "app/rate_limit.py").is_file():
        raise RuntimeError("Missing reviewed application")
    for label in ("db", "web"):
        keycloak_setup.HOME = path.parent / label
        keycloak_setup.HOME.mkdir()
        keycloak_setup.certificate()


def run(work: Path, rid: str, containers: list[str]) -> None:
    payload = work / "payload"
    payload.mkdir()
    stage(payload)
    env = os.environ.copy()
    for key in (
        "COPY_PG",
        "POSTGRES_PASSWORD",
        "SOURCE_KC",
        "COPY_KC",
        "SOURCE_ADMIN",
        "COPY_ADMIN",
    ):
        env[key] = secrets.token_urlsafe(32)
    db = f"{work}/db/tls:/db:ro"
    web = f"{work}/web/tls:/tls:ro"

    def start(label, image, *args, command=()):
        name = f"dr-{rid}-{label}"
        cid = docker(
            "run",
            "--pull=never",
            "-d",
            "--rm",
            "--log-driver",
            "none",
            "--name",
            name,
            "--label",
            "cykord.offline=" + rid,
            "--network",
            "container:" + containers[0] if containers else "none",
            *args,
            image,
            *command,
            env=env,
        )
        containers.append(cid)
        return cid

    def postgres(label, port):
        if label == "copy":
            env["POSTGRES_PASSWORD"] = env["COPY_PG"]
        return start(
            label,
            PG,
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "--tmpfs",
            "/tmp",
            "-v",
            db,
            "--entrypoint",
            "bash",
            command=(
                "-ec",
                "install -m600 -o postgres /db/localhost.key /tmp/server.key; "
                "exec docker-entrypoint.sh postgres -p " + str(port) + " -c ssl=on "
                "-c ssl_cert_file=/db/localhost.pem -c ssl_key_file=/tmp/server.key "
                "-c listen_addresses=127.0.0.1 -c log_statement=none",
            ),
        )

    src = postgres("source", 5432)
    if docker("inspect", "-f", "{{.HostConfig.NetworkMode}}", src) != "none":
        raise RuntimeError("Expected network isolation")
    ctl = start(
        "runner",
        WEB,
        "--platform",
        "linux/amd64",
        "--user",
        "0",
        "--read-only",
        "--tmpfs",
        "/tmp",
        "-v",
        web,
        "-v",
        f"{work}/db/tls/localhost.pem:/db.pem:ro",
        "-v",
        f"{payload}:/trial:ro",
        "-w",
        "/trial",
        "-e",
        "PYTHONPATH=/trial",
        *[
            v
            for key in (
                "COPY_PG",
                "POSTGRES_PASSWORD",
                "SOURCE_KC",
                "COPY_KC",
                "SOURCE_ADMIN",
                "COPY_ADMIN",
            )
            for v in ("-e", key)
        ],
        "--entrypoint",
        "sleep",
        command=("1200",),
    )

    def keycloak(label, port, dbport, bootstrap=False):
        env["KC_DB_PASSWORD"] = env["SOURCE_KC" if port == 8443 else "COPY_KC"]
        env["KC_BOOTSTRAP_ADMIN_PASSWORD"] = env["SOURCE_ADMIN" if port == 8443 else "COPY_ADMIN"]
        args = [
            "-v",
            web,
            "-v",
            f"{work}/db/tls/localhost.pem:/db.pem:ro",
            "-e",
            "KC_DB=postgres",
            "-e",
            "KC_DB_USERNAME=keycloak_app",
            "-e",
            "KC_DB_PASSWORD",
            "-e",
            "KC_DB_SCHEMA=keycloak",
            "-e",
            "KC_DB_URL=jdbc:postgresql://127.0.0.1:"
            + str(dbport)
            + "/keycloak_staging?sslmode=verify-full&sslrootcert=/db.pem",
            "-e",
            "KC_CACHE=local",
            "-e",
            "KC_DB_POOL_MAX_SIZE=5",
        ]
        if bootstrap:
            args += ["-e", "COPY_ADMIN"]
            cmd = (
                "bootstrap-admin",
                "user",
                "--username",
                "recovery-only",
                "--password:env",
                "COPY_ADMIN",
                "--no-prompt",
            )
        else:
            if port == 8443:
                args += [
                    "-e",
                    "KC_BOOTSTRAP_ADMIN_USERNAME=cykord-bootstrap",
                    "-e",
                    "KC_BOOTSTRAP_ADMIN_PASSWORD",
                ]
            cmd = (
                "start",
                "--hostname=https://127.0.0.1:" + str(port),
                "--https-port=" + str(port),
                "--http-enabled=false",
                "--https-certificate-file=/tls/localhost.pem",
                "--https-certificate-key-file=/tls/localhost.key",
            )
        return start(label, KC, *args, command=cmd)

    with subprocess.Popen(
        ["docker", "exec", "-i", ctl, "python", "-u", "-m", "scripts.recovery_fixture", rid],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as worker:
        try:
            for line in worker.stdout:
                step = line.strip()
                if step == "START_SOURCE":
                    keycloak("login", 8443, 5432)
                elif step == "SNAPSHOT":
                    for database in ("cykord_staging", "keycloak_staging"):
                        docker(
                            "exec",
                            src,
                            "pg_dump",
                            "-U",
                            "postgres",
                            "-Fc",
                            "-f",
                            "/tmp/" + database,
                            database,
                        )
                elif step == "CREATE_COPY":
                    target = postgres("copy", 5433)
                    rows = docker("ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}")
                    inventory = [tuple(line.split()) for line in rows.splitlines()]
                    check_target(rid, src, target, inventory)
                elif step == "RESTORE":
                    for database in ("cykord_staging", "keycloak_staging"):
                        docker(
                            "exec",
                            "-e",
                            "COPY_PG",
                            src,
                            "bash",
                            "-ec",
                            'export PGPASSWORD="$COPY_PG" PGSSLMODE=verify-full '
                            "PGSSLROOTCERT=/db/localhost.pem; "
                            "exec pg_restore -h 127.0.0.1 -p 5433 -U postgres -e -1 -d "
                            + database
                            + " /tmp/"
                            + database,
                            env=env,
                        )
                elif step == "START_COPY":
                    admin = keycloak("control", 9443, 5433, True)
                    if docker("wait", admin) != "0":
                        raise RuntimeError("Copy administrator startup failed")
                    keycloak("recovered", 9443, 5433)
                else:
                    print(step, flush=True)
                    continue
                worker.stdin.write("OK\n")
                worker.stdin.flush()
        finally:
            worker.stdin.close()
        if worker.wait():
            raise SystemExit("Recovery check failed")


def receipt(root: Path, rid: str) -> Path:
    if not re.fullmatch("[0-9a-f]{32}", rid):
        raise ValueError("Invalid run ID")
    out = root / rid
    out.mkdir(parents=True, exist_ok=False)
    return out


def check_target(rid: str, source: str, target: str, inventory: list[tuple[str, str]]) -> None:
    expected = f"dr-{rid}-copy"
    if not source or not target or source == target:
        raise ValueError("Source and target must differ")
    if [(cid, n) for cid, n in inventory if n.startswith(expected)] != [(target, expected)]:
        raise ValueError("Missing or ambiguous recovery copy")
    if [(cid, n) for cid, n in inventory if cid == source] != [(source, f"dr-{rid}-source")]:
        raise ValueError("Unexpected source")


def main():
    if not docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").startswith(
        "unix://"
    ) or os.environ.get("DOCKER_HOST"):
        raise SystemExit("Use a local Docker socket")
    os.umask(0o077)
    rid = uuid4().hex
    output = receipt(ROOT / ".local/verification/service-recovery", rid)
    print("Run", rid, flush=True)
    containers = []
    with tempfile.TemporaryDirectory(dir=ROOT / ".local") as tmp:
        try:
            run(Path(tmp), rid, containers)
        finally:
            for cid in reversed(containers):
                subprocess.run(
                    ["docker", "stop", "-t", "4", cid],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            if docker("ps", "-aq", "--filter", "label=cykord.offline=" + rid):
                raise RuntimeError("Cleanup incomplete")
            print("Disposable containers removed.", flush=True)
    (output / "passed.txt").write_text(f"Offline run {rid} Flask {FLASK} cleanup verified\n")


if __name__ == "__main__":
    main()
