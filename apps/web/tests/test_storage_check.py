import ssl
from secrets import token_hex
from unittest.mock import Mock
from urllib.parse import urlsplit

import check_storage
import pytest


def settings():
    return {
        "APP_ENV": "test",
        "R2_TEST_ACCOUNT_ID": token_hex(16),
        "R2_TEST_BUCKET": "mock-bucket",
        "R2_TEST_ACCESS_KEY_ID": token_hex(),
        "R2_TEST_SECRET_ACCESS_KEY": token_hex(),
    }


@pytest.mark.parametrize(
    "change",
    [
        {"APP_ENV": "production"},
        {"R2_TEST_BUCKET": "other"},
        {"R2_PRIVATE_BUCKET": "mock-bucket"},
        {"R2_TEST_ACCESS_KEY_ID": ""},
        {"R2_TEST_SECRET_ACCESS_KEY": ""},
    ],
)
def test_configuration_guards(monkeypatch, change):
    client = Mock()
    monkeypatch.setattr(check_storage, "r2_client", client)
    with pytest.raises(ValueError):
        check_storage.check(settings() | change, "mock-bucket")
    client.assert_not_called()


@pytest.mark.parametrize(
    "fault", ["none", "public", "corrupt", "expired", "missing_auth", "bad_request"]
)
def test_round_trip_and_cleanup(monkeypatch, fault, caplog):
    env = settings()
    client = Mock()
    monkeypatch.setattr(check_storage, "r2_client", lambda *args: client)
    clock = Mock()

    def get(url):
        put = client.put_object.call_args.kwargs
        assert put["IfNoneMatch"] == "*"
        assert urlsplit(url).path == f"/mock-bucket/{put['Key']}"
        if not urlsplit(url).query:
            if fault in ("missing_auth", "bad_request"):
                message = b"Authorization" if fault == "missing_auth" else b"Invalid bucket"
                return 400, b"<Code>InvalidArgument</Code><Message>" + message + b"</Message>"
            return (200 if fault == "public" else 403), b""
        if clock.called:
            return (200 if fault == "expired" else 403), b""
        return 200, b"" if fault == "corrupt" else put["Body"]

    if fault in ("none", "missing_auth"):
        check_storage.check(env, "mock-bucket", get, clock)
        clock.assert_called_once_with(check_storage.TTL + 2)
    else:
        with pytest.raises(RuntimeError):
            check_storage.check(env, "mock-bucket", get, clock)
    client.delete_object.assert_called_once_with(
        Bucket="mock-bucket", Key=client.put_object.call_args.kwargs["Key"]
    )
    assert env["R2_TEST_SECRET_ACCESS_KEY"] not in caplog.text
    assert "X-Amz-Signature" not in caplog.text


def test_failed_upload_never_deletes_existing_object(monkeypatch):
    client = Mock()
    client.put_object.side_effect = RuntimeError("conflict")
    monkeypatch.setattr(check_storage, "r2_client", lambda *args: client)
    with pytest.raises(RuntimeError, match="conflict"):
        check_storage.check(settings(), "mock-bucket")
    client.delete_object.assert_not_called()


def test_cleanup_failure_redacts_credentials(monkeypatch, capsys):
    env = settings()
    client = Mock()
    client.delete_object.side_effect = OSError("cleanup unavailable")
    monkeypatch.setattr(check_storage, "r2_client", lambda *args: client)
    with pytest.raises(OSError):
        check_storage.check(env, "mock-bucket", lambda url: (200, b""))
    notice = capsys.readouterr().out
    assert client.put_object.call_args.kwargs["Key"] in notice
    assert env["R2_TEST_SECRET_ACCESS_KEY"] not in notice
    assert "X-Amz" not in notice


def test_https_transport_is_bounded(monkeypatch):
    connection = Mock()
    monkeypatch.setattr(check_storage, "HTTPSConnection", connection)
    with pytest.raises(ValueError):
        check_storage.fetch("http://storage.invalid/key")
    connection.assert_not_called()
    response = connection.return_value.getresponse.return_value
    response.status = 302
    response.read.return_value = b"redirect"
    assert check_storage.fetch("https://storage.invalid/key?q=test") == (302, b"redirect")
    context = connection.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert context.get_ca_certs()
    connection.return_value.request.assert_called_once_with("GET", "/key?q=test")
    response.read.assert_called_once_with(check_storage.SIZE + 1)
    connection.return_value.close.assert_called_once()


def test_private_settings(tmp_path):
    path = tmp_path / "settings"
    values = settings()
    del values["APP_ENV"]
    fields = "".join(f"{k}={v}\n" for k, v in values.items())
    path.write_text(fields)
    path.chmod(0o600)
    assert check_storage.local_settings(path) == values
    for invalid in ("", fields + "APP_ENV=production", fields + fields, fields + "unexpected"):
        path.write_text(invalid)
        with pytest.raises(ValueError):
            check_storage.local_settings(path)
