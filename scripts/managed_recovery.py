"""Single approved service drill. Cloud provisioning and copy deletion stay in the console."""

import json
import os
import secrets
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import warnings
from datetime import datetime
from getpass import GetPassWarning, getpass
from pathlib import Path
from uuid import UUID

import jwt
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy.engine import Connection

from scripts import offline_recovery as local
from scripts import recovery_transport as transport
from scripts import service_preflight as gate
from scripts import staging_login
from scripts import staging_recovery as dr
from scripts.staging_identity import Stop, require

TLS = dr.ROOT / ".local/keycloak/tls"


def login(mode: str) -> dict[str, str]:
    print("Sign in as studio-demo on", mode, "using a private browser window.", flush=True)
    return json.loads(
        subprocess.check_output(
            [dr.ROOT / "studio-env/bin/python", "-m", "scripts.drill_login", mode], timeout=160
        )
    )


def source_session(access: str, identity: str, subject: str) -> str:
    try:
        claims = staging_login.verified_claims(access, identity)
    except staging_login.LoginRejected as exc:
        raise Stop(str(exc)) from None
    except (jwt.PyJWTError, ValueError):
        raise Stop("Source token signature or claims verification failed.") from None
    require(claims["sub"] == subject, "Signed account differs from the staging profile.")
    sid = claims.get("sid")
    if not isinstance(sid, str) or not sid.strip() or not sid.isprintable():
        raise Stop("Missing or invalid signed session ID.")
    return sid


def postgres_peer(host: str, ca: Path) -> tuple[bytes, set[str]]:
    """Verify PostgreSQL TLS without sending credentials or a startup packet."""
    context = ssl.create_default_context(cafile=str(ca))
    context.hostname_checks_common_name = False
    with socket.create_connection((host, 25060), timeout=10) as sock:
        sock.sendall(struct.pack("!II", 8, 80877103))  # PostgreSQL SSLRequest
        require(sock.recv(1) == b"S", "PostgreSQL TLS negotiation refused.")
        with context.wrap_socket(sock, server_hostname=host) as tls:
            certificate = x509.load_der_x509_certificate(tls.getpeercert(binary_form=True))
    names = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    key = certificate.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return key, set(names.value.get_values_for_type(x509.DNSName))


def pin_copy(source_id: str, copy_id: str, source: str, host: str, ca: Path) -> None:
    require(UUID(source_id) != UUID(copy_id), "Identical database IDs.")
    gate.check_host(source, restored=False)
    gate.check_host(host, restored=True)
    require(ca.is_file() and not ca.samefile(dr.CA), "Use a separate copy CA file.")
    peers = []
    for label, endpoint, root in (("source", source, dr.CA), ("copy", host, ca)):
        try:
            peers.append(postgres_peer(endpoint, root))
        except (OSError, ValueError, x509.ExtensionNotFound) as exc:
            raise Stop(f"TLS check failed for {label} ({type(exc).__name__}).") from None
    (original, original_names), (restored, restored_names) = peers
    require(original != restored, "Database server keys must be distinct.")
    require(
        source in original_names
        and host in restored_names
        and host not in original_names
        and source not in restored_names,
        "Expected separate, exact database certificate names.",
    )


def run_services(
    work: Path, host: str, ca: Path, credentials: dict[str, str], data: dict, ids: list[str]
) -> UUID:
    payload = work / "payload"
    payload.mkdir()
    local.stage(payload)
    for module in ("recovered_service", "service_preflight"):
        shutil.copyfile(dr.ROOT / f"scripts/{module}.py", payload / f"scripts/{module}.py")
    shutil.copyfile(ca, work / "copy.pem")
    (work / "hosts").write_text("127.0.0.1 localhost " + host + "\n")
    env = dict(
        os.environ, KC_DB_PASSWORD=credentials["keycloak_app"], COPY_ADMIN=secrets.token_urlsafe(36)
    )
    label = "cykord.service=" + data["rid"]
    mounts = ["-v", f"{work}/copy.pem:/db.pem:ro"]
    for suffix in ("key", "pem"):
        path = "localhost." + suffix
        mounts.extend(["-v", f"{TLS / path}:/tls/{path}:ro"])

    def start(image: str, args: list[str], cmd: list[str], remove: bool = True) -> str:
        cid = local.docker(
            "run",
            "--pull=never",
            "-d",
            *(["--rm"] if remove else []),
            "--log-driver",
            "none",
            "--label",
            label,
            "--network",
            "container:" + ids[0] if ids else "none",
            *mounts,
            *args,
            image,
            *cmd,
            env=env,
        )
        ids.append(cid)
        return cid

    controller = start(
        local.WEB,
        [
            "--platform",
            "linux/amd64",
            "--user",
            "0",
            "--read-only",
            "--tmpfs",
            "/tmp",
            "--add-host",
            host + ":127.0.0.1",
            "-v",
            f"{payload}:/trial:ro",
            "-w",
            "/trial",
            "-e",
            "PYTHONPATH=/trial",
            "--entrypoint",
            "sleep",
        ],
        ["3600"],
    )
    require(
        local.docker("inspect", "-f", "{{.HostConfig.NetworkMode}}", controller) == "none",
        "Unexpected network.",
    )
    args = [
        "-v",
        f"{work}/hosts:/copy-hosts:ro",
        "-e",
        "JAVA_OPTS_APPEND=-Djdk.net.hosts.file=/copy-hosts",
        "-e",
        "KC_DB=postgres",
        "-e",
        "KC_DB_USERNAME=keycloak_app",
        "-e",
        "KC_DB_PASSWORD",
        "-e",
        "KC_DB_SCHEMA=keycloak",
        "-e",
        "KC_DB_URL=jdbc:postgresql://"
        + host
        + ":25060/keycloak_staging?sslmode=verify-full&sslrootcert=/db.pem",
        "-e",
        "KC_CACHE=local",
        "-e",
        "KC_DB_POOL_MAX_SIZE=5",
    ]
    with transport.database(controller, host):
        init = start(
            local.KC,
            args + ["-e", "COPY_ADMIN"],
            [
                "bootstrap-admin",
                "user",
                "--username",
                "recovery-only",
                "--password:env",
                "COPY_ADMIN",
                "--no-prompt",
            ],
            False,
        )
        require(local.docker("wait", init) == "0", "Copy-only administration failed.")
        local.docker("rm", init)
        ids.remove(init)
        start(
            local.KC,
            args,
            [
                "start",
                "--hostname=https://127.0.0.1:9443",
                "--https-port=9443",
                "--http-enabled=false",
                "--https-certificate-file=/tls/localhost.pem",
                "--https-certificate-key-file=/tls/localhost.key",
            ],
        )
        with subprocess.Popen(
            ["docker", "exec", "-i", controller, "python", "-u", "-m", "scripts.recovered_service"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as proc:
            try:
                proc.stdin.write(
                    json.dumps(
                        dict(
                            data,
                            host=host,
                            admin=env["COPY_ADMIN"],
                            migrator=credentials[dr.MIGRATOR],
                            app=credentials["cykord_app"],
                        )
                    )
                    + "\n"
                )
                proc.stdin.flush()
                require(proc.stdout.readline().strip() == "ISOLATED", "Copy isolation incomplete.")
                print("Copy session and signing isolation verified.")
                with transport.browser(controller):
                    tokens = login("copy")
                    proc.stdin.write(json.dumps(tokens) + "\n")
                    proc.stdin.flush()
                    request = UUID(proc.stdout.readline().strip())
                    require(proc.wait(timeout=20) == 0, "Profile verification failed.")
                    return request
            finally:
                if proc.poll() is None:
                    proc.terminate()


def cleanup(ids: list[str], rid: str) -> None:
    label = "cykord.service=" + rid
    for cid in reversed(ids):
        matches = local.docker("ps", "-aq", "--no-trunc", "--filter", "label=" + label).splitlines()
        if cid in matches:
            local.docker("stop", "-t", "4", cid)
            if (
                cid
                in local.docker(
                    "ps", "-aq", "--no-trunc", "--filter", "label=" + label
                ).splitlines()
            ):
                local.docker("rm", cid)
    require(
        not local.docker("ps", "-aq", "--filter", "label=" + label), "Inspect drill containers."
    )


def mark_once(db: Connection, previous: UUID) -> None:
    # Hold the session lock across both commits. This connection uses NullPool.
    require(
        db.exec_driver_sql("SELECT pg_try_advisory_lock(1231, 20261231)").scalar_one(),
        "Another recovery launcher is active.",
    )
    rows = db.exec_driver_sql("""
        SELECT request_id, action FROM system.audit_logs
        WHERE action IN ('recovery.before', 'recovery.after')
        ORDER BY occurred_at DESC LIMIT 2
    """).all()
    require(
        rows == [(previous, "recovery.after"), (previous, "recovery.before")],
        "Unexpected or incomplete recovery markers. Stop and inspect the source.",
    )
    dr.mark(db)


def main() -> None:
    require(sys.argv[1:] == [gate.COPY], "Use only the current approved launcher.")
    require(sys.stdin.isatty(), "Interactive terminal required.")
    os.umask(0o077)
    warnings.simplefilter("error", GetPassWarning)
    for name in list(os.environ):
        if name.startswith("PG"):
            del os.environ[name]
    gate.check_run(gate.RUN)
    source = (dr.HOME / "api-db-host").read_text().strip()
    gate.check_host(source, restored=False)
    source_id = str(UUID((dr.HOME / "service-source-id").read_text().strip()))
    prior = json.loads((dr.HOME / "service-1231/pitr-markers.json").read_text())
    require(prior["point"] == "2026-12-31T02:05:46+00:00", "Unexpected prior receipt.")
    previous = UUID(prior["id"])
    dr.COPY = gate.COPY
    dr.HOME = gate.RUN
    dr.STATE = gate.RUN / "pitr-markers.json"
    secret = getpass("Original cykord_migrator password (hidden): ")
    with dr.connection(source, dr.CA, dr.MIGRATOR, secret, True) as db:
        subject = gate.check_source(db)
        uid = db.exec_driver_sql("SELECT id FROM identity.users").scalar_one()
    with dr.connection(
        source,
        dr.CA,
        "keycloak_app",
        getpass("Original keycloak_app database password (hidden): "),
        True,
    ) as db:
        gate.check_realm(db, subject)
    print("Source preflight passed. Preparing new drill 1231b.")
    try:
        live = login("source")
    except (ValueError, subprocess.SubprocessError):
        raise Stop("Source browser login or token handoff failed before markers.") from None
    session = source_session(live["access_token"], live["id_token"], subject)
    print("Source account and signed session verified. Checking prior markers.", flush=True)
    with dr.connection(source, dr.CA, dr.MIGRATOR, secret, False) as db:
        mark_once(db, previous)
    state = json.loads(dr.STATE.read_text())
    rid = state["id"]
    t0 = datetime.fromisoformat(state["end"])
    signal.alarm(3540)
    print("Start restore now. Use only the new copy after firewall isolation.")
    copy_id = input("New copy cluster UUID: ").strip()
    host = input("Copy public hostname: ").strip()
    ca = Path(input("Separate downloaded copy CA path: ").strip()).expanduser()
    pin_copy(source_id, copy_id, source, host, ca)
    with (gate.RUN / "copy.json").open("x") as out:
        json.dump(dict(id=copy_id, source=source_id, name=gate.COPY, run=rid), out)
    credentials = {
        role: getpass(f"Reset COPY {role} password (hidden): ")
        for role in (dr.MIGRATOR, "cykord_app", "keycloak_app")
    }
    fresh = getpass("Choose a new copy-only studio-demo password (16+ characters): ")
    require(
        len(fresh) >= 16
        and all(credentials.values())
        and len(set([fresh, secret, *credentials.values()])) == 5,
        "Distinct drill credentials required.",
    )
    dr.verify(host, ca, credentials)
    with dr.connection(host, ca, "keycloak_app", credentials["keycloak_app"], True) as db:
        gate.check_realm(db, subject)
    ids = []
    try:
        with tempfile.TemporaryDirectory() as work:
            request = run_services(
                Path(work),
                host,
                ca,
                credentials,
                dict(
                    subject=subject,
                    uid=str(uid),
                    session=session,
                    old=live["access_token"],
                    fresh=fresh,
                    rid=rid,
                ),
                ids,
            )
            with dr.connection(source, dr.CA, dr.MIGRATOR, secret, True) as db:
                require(
                    not dr.markers(db, request)
                    and dr.markers(db, UUID(rid)) == ["recovery.before", "recovery.after"],
                    "Source audit mismatch.",
                )
                require(gate.check_source(db) == subject, "Source changed.")
                end = db.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
            elapsed = (end - t0).total_seconds()
            require(0 <= elapsed <= 3600, "Recovery objective missed.")
    finally:
        signal.alarm(0)
        cleanup(ids, rid)
    with (gate.RUN / "profile.json").open("x") as out:
        json.dump(dict(request=str(request), seconds=elapsed, t1=end.isoformat()), out)
    print(f"Verified profile and isolation in {elapsed:.1f}s. Delete only the approved copy.")


def abort(*_args: object) -> None:
    raise Stop("Time limit reached. Begin cleanup.")


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, abort)
    try:
        main()
    except Stop as exc:
        sys.exit(str(exc))
    except Exception as exc:
        sys.exit(
            f"Drill stopped ({type(exc).__name__}). Inspect and clean up only the confirmed copy."
        )
