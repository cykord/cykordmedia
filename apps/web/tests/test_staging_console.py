import os
import select
import subprocess
import time
from pathlib import Path

import pytest

termios = pytest.importorskip("termios")
script = Path(__file__).resolve().parents[3] / "scripts/staging_users.sh"
# Exercise the actual input routine without reaching any Keycloak endpoint.
prefix, boundary, _ = script.read_text().partition("page=$(welcome)")
assert boundary
probe = prefix + "secret bootstrap trial\nCYKORD_SETUP\n"
env = {
    "PATH": os.environ["PATH"],
    "KC_DB_SCHEMA": "keycloak",
    "KC_HOSTNAME": "https://cykord-staging-auth-phfya.ondigitalocean.app",
}


def test_refuses_pipe():
    result = subprocess.run(
        ["bash", "-c", probe], env=env, input=b"", capture_output=True, timeout=5
    )
    assert result.returncode == 1
    assert b"No interactive console" in result.stderr


@pytest.mark.parametrize(("value", "status"), [(b"A" * 32, 0), (b"short", 1)])
def test_detached_console_echo(value, status):
    master, slave = os.openpty()
    with subprocess.Popen(
        ["bash", "-c", probe],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        env=env,
        start_new_session=True,
    ) as process:
        os.close(slave)
        try:
            assert select.select([master], [], [], 5)[0]
            assert b"Enter trial" in os.read(master, 1024)
            os.write(master, value + b"\n")
            output = bytearray()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if select.select([master], [], [], 0.1)[0]:
                    try:
                        chunk = os.read(master, 1024)
                    except OSError:
                        break
                    if not chunk:
                        break
                    output.extend(chunk)
                elif process.poll() is not None:
                    break
            assert process.wait(timeout=2) == status
            assert value not in output
        finally:
            os.close(master)
            if process.poll() is None:
                process.kill()
