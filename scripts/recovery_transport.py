"""Carry opaque TLS streams between the isolated drill namespace and two fixed peers."""

import socket
import socketserver
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager

from scripts.service_preflight import check_host

# One Docker exec per stream. No destination is ever supplied by a container.
PIPE = """
import os, socket, sys, threading, uuid
if sys.argv[1] == 'database':
    listener=socket.socket()
    listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    listener.bind(('127.0.0.1',25060))
    listener.listen(16)
    print('ready',flush=True)
    while True:
        conn,_=listener.accept()
        name='/tmp/'+uuid.uuid4().hex
        gate=socket.socket(socket.AF_UNIX)
        gate.bind(name)
        gate.listen(1)
        print(name,flush=True)
        gate.settimeout(10)
        local,_=gate.accept()
        gate.close()
        os.unlink(name)
        def copy(a,b):
            try:
                while data:=a.recv(65536):
                    b.sendall(data)
            finally:
                b.shutdown(socket.SHUT_WR)
        for a,b in [(conn,local),(local,conn)]:
            threading.Thread(target=copy,args=(a,b),daemon=True).start()
elif sys.argv[1].startswith('/tmp/'):
    conn=socket.socket(socket.AF_UNIX)
    conn.connect(sys.argv[1])
else:
    conn=socket.create_connection(('127.0.0.1',9443),10)
    conn.settimeout(None)
def send():
    try:
        while data:=os.read(0,65536):
            conn.sendall(data)
    finally:
        conn.shutdown(socket.SHUT_WR)
threading.Thread(target=send,daemon=True).start()
while data:=conn.recv(65536):
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
"""


def channel(container: str, mode: str) -> subprocess.Popen:
    return subprocess.Popen(
        ["docker", "exec", "-i", container, "python", "-u", "-c", PIPE, mode],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )


def stream(peer: socket.socket, proc: subprocess.Popen) -> None:
    def send() -> None:
        try:
            while data := peer.recv(65536):
                proc.stdin.write(data)
                proc.stdin.flush()
        except (OSError, ValueError):
            pass
        finally:
            proc.stdin.close()

    with peer, proc:
        threading.Thread(target=send, daemon=True).start()
        try:
            while data := proc.stdout.read1(65536):
                peer.sendall(data)
        finally:
            try:
                peer.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            if proc.poll() is None:
                proc.terminate()


@contextmanager
def browser(container: str) -> Iterator[None]:
    class Login(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            stream(self.request, channel(container, "login"))

    with socketserver.ThreadingTCPServer(("127.0.0.1", 9443), Login) as server:
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield
        finally:
            server.shutdown()


def serve_database(container: str, address: tuple[str, int], listener: subprocess.Popen) -> None:
    import re

    for line in listener.stdout:
        name = line.strip().decode()
        if not re.fullmatch("/tmp/[0-9a-f]{32}", name):
            return
        peer = socket.create_connection(address, 10)
        peer.settimeout(None)
        threading.Thread(target=stream, args=(peer, channel(container, name)), daemon=True).start()


@contextmanager
def database(container: str, host: str) -> Iterator[None]:
    check_host(host, restored=True)
    with channel(container, "database") as listener:
        try:
            if listener.stdout.readline() != b"ready\n":
                raise RuntimeError("Isolated listener unavailable")
            worker = threading.Thread(
                target=serve_database, args=(container, (host, 25060), listener), daemon=True
            )
            worker.start()
            yield
            if not worker.is_alive():
                raise RuntimeError("Database transport stopped")
        finally:
            listener.terminate()
