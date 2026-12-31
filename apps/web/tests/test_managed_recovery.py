from unittest.mock import Mock, patch
from uuid import uuid4

import pytest

from scripts import managed_recovery as drill
from scripts import recovery_transport as transport

SOURCE = "cykord-staging-pg-do-user-1-0.k.db.ondigitalocean.com"
TARGET = SOURCE.replace("cykord-staging-pg", drill.gate.COPY)


def test_endpoint_guards_before_connection(tmp_path, monkeypatch):
    source, copy = str(uuid4()), str(uuid4())
    ca = tmp_path / "source"
    ca.touch()
    monkeypatch.setattr(drill.dr, "CA", ca)
    other = tmp_path / "restored"
    other.touch()
    with patch.object(drill, "postgres_peer") as peer:
        for ident, host, cert in [
            (source, TARGET, other),
            (copy, SOURCE, other),
            (copy, TARGET, ca),
        ]:
            with pytest.raises(drill.Stop):
                drill.pin_copy(source, ident, SOURCE, host, cert)
        peer.assert_not_called()


@pytest.mark.parametrize(
    "bad", [(b"same", {TARGET}), (b"new", {SOURCE, TARGET}), (b"new", {"other"}), TimeoutError()]
)
def test_indistinguishable_or_unavailable_copy_rejected(tmp_path, monkeypatch, bad):
    root = tmp_path / "source"
    root.touch()
    monkeypatch.setattr(drill.dr, "CA", root)
    other = tmp_path / "copy"
    other.touch()
    with (
        patch.object(drill, "postgres_peer", side_effect=[(b"same", {SOURCE}), bad]),
        pytest.raises(drill.Stop),
    ):
        drill.pin_copy(str(uuid4()), str(uuid4()), SOURCE, TARGET, other)


def test_relay_refuses_source_before_opening():
    with patch.object(transport, "channel") as channel, pytest.raises(drill.Stop):
        with transport.database("unused", SOURCE):
            pytest.fail()
    channel.assert_not_called()


def test_mark_once_requires_lock_and_exact_previous_pair():
    previous = uuid4()
    db = Mock()
    result = db.exec_driver_sql.return_value
    pair = [(previous, "recovery.after"), (previous, "recovery.before")]
    with patch.object(drill.dr, "mark") as mark:
        for locked, rows in [
            (False, pair),
            (True, []),
            (True, pair[:1]),
            (True, [(uuid4(), "recovery.before"), pair[0]]),
            (True, [(uuid4(), "recovery.after"), (uuid4(), "recovery.before")]),
        ]:
            result.scalar_one.return_value = locked
            result.all.return_value = rows
            with pytest.raises(drill.Stop):
                drill.mark_once(db, previous)
        mark.assert_not_called()
        result.all.return_value = pair
        drill.mark_once(db, previous)
        mark.assert_called_once_with(db)


@pytest.mark.parametrize("args", [[], ["cykord-staging-pg-drill-1231"]])
def test_expired_launcher_stops_before_prompts(monkeypatch, args):
    monkeypatch.setattr(drill.sys, "argv", ["managed_recovery", *args])
    with pytest.raises(drill.Stop, match="current approved launcher"):
        drill.main()


def test_distinct_servers_under_one_ca(tmp_path, monkeypatch):
    import socket
    import ssl
    import struct
    from concurrent.futures import ThreadPoolExecutor
    from datetime import UTC, datetime, timedelta

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    def issue(name, authority=None):
        private = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name.split(".")[0])])
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(authority[0].subject if authority else subject)
            .serial_number(x509.random_serial_number())
            .public_key(private.public_key())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(
                x509.BasicConstraints(ca=authority is None, path_length=None), critical=True
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(private.public_key()), False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(
                    (authority[1] if authority else private).public_key()
                ),
                False,
            )
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=authority is None,
                    crl_sign=authority is None,
                    encipher_only=False,
                    decipher_only=False,
                ),
                True,
            )
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
            .sign(authority[1] if authority else private, hashes.SHA256())
        )
        return cert, private

    root = issue("test-root")
    ca = tmp_path / "source.crt"
    copy_ca = tmp_path / "copy.crt"
    for path in (ca, copy_ca):
        path.write_bytes(root[0].public_bytes(serialization.Encoding.PEM))
    monkeypatch.setattr(drill.dr, "CA", ca)

    # Exchange TLS close_notify in the fixture so EOF is unambiguous across OpenSSL versions.
    class ProbeSocket(ssl.SSLSocket):
        def __exit__(self, exc_type, exc, tb):
            if exc_type is None:
                self.unwrap()
            return super().__exit__(exc_type, exc, tb)

    default_context = ssl.create_default_context

    def probe_context(**kwargs):
        context = default_context(**kwargs)
        context.sslsocket_class = ProbeSocket
        return context

    monkeypatch.setattr(ssl, "create_default_context", probe_context)

    def serve(sock, name):
        with sock:
            cert, key = issue(name, root)
            path = tmp_path / name
            path.write_bytes(
                cert.public_bytes(serialization.Encoding.PEM)
                + key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            # The probe closes after the handshake. Avoid racing it with TLS 1.3 tickets.
            ctx.num_tickets = 0
            ctx.load_cert_chain(path)
            assert sock.recv(8) == struct.pack("!II", 8, 80877103)
            sock.sendall(b"S")
            with ctx.wrap_socket(sock, server_side=True) as tls:
                assert tls.recv(1) == b""
                tls.unwrap()

    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = []

        def connect(address, timeout):
            assert address[1] == 25060
            client, server = socket.socketpair()
            for endpoint in (client, server):
                endpoint.settimeout(timeout)
            tasks.append(pool.submit(serve, server, address[0]))
            return client

        monkeypatch.setattr(socket, "create_connection", connect)
        try:
            drill.pin_copy(str(uuid4()), str(uuid4()), SOURCE, TARGET, copy_ca)
        finally:
            for task in tasks:
                task.result()
        assert len(tasks) == 2
