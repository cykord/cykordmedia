"""Exercise both connections together without a cloud endpoint or staging credentials."""

import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from scripts import keycloak_setup, recovery_transport
from scripts.offline_recovery import WEB, docker
from scripts.staging_identity import require

SERVER = """
import ssl,socketserver
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain('/tls/localhost.pem','/tls/localhost.key')
class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        with ctx.wrap_socket(self.request,server_side=True) as peer:
            peer.sendall(peer.recv(4096))
socketserver.ThreadingTCPServer(('127.0.0.1',9443),Echo).serve_forever()
"""
CLIENT = """
import ssl,socket
ctx=ssl.create_default_context(cafile='/tls/localhost.pem')
raw=socket.create_connection(('127.0.0.1',25060),10)
with ctx.wrap_socket(raw,server_hostname='127.0.0.1') as peer:
    peer.sendall(b'local-probe')
    assert peer.recv(100)==b'local-probe'
"""


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(keycloak_setup, "HOME", Path(tmp)):
            keycloak_setup.certificate()
        ctl = docker(
            "run",
            "--pull=never",
            "--platform",
            "linux/amd64",
            "--network",
            "none",
            "--user",
            "0",
            "--rm",
            "-d",
            "-v",
            tmp + "/tls:/tls:ro",
            "--entrypoint",
            "python",
            WEB,
            "-c",
            SERVER,
        )
        try:
            require(
                docker("inspect", "-f", "{{.HostConfig.NetworkMode}}", ctl) == "none", "network"
            )
            time.sleep(1)
            with (
                recovery_transport.browser(ctl),
                recovery_transport.channel(ctl, "database") as proc,
            ):
                try:
                    require(proc.stdout.readline() == b"ready\n", "listener")
                    with ThreadPoolExecutor(max_workers=6) as pool:
                        worker = pool.submit(
                            recovery_transport.serve_database, ctl, ("127.0.0.1", 9443), proc
                        )
                        try:
                            checks = [
                                pool.submit(
                                    subprocess.run,
                                    ["docker", "exec", ctl, "python", "-c", CLIENT],
                                    check=True,
                                    timeout=30,
                                )
                                for _ in range(5)
                            ]
                            for check in checks:
                                check.result()
                        finally:
                            proc.terminate()
                            worker.result(timeout=5)
                finally:
                    proc.terminate()
        finally:
            docker("stop", "-t", "2", ctl)
    print("Five concurrent verified TLS streams passed and isolated test container stopped.")


if __name__ == "__main__":
    main()
