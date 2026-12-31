"""Offline safety checks. No staging credentials or connections."""

from unittest.mock import Mock

import pytest

from scripts import staging_identity as stage

HOST = "cykord-staging-pg-do-user-123-0.b.db.ondigitalocean.com"


@pytest.mark.parametrize(
    "host,port",
    [
        ("production.db.ondigitalocean.com", "25060"),
        (HOST + ".example.org", "25060"),
        (HOST + ",localhost", "25060"),
        (HOST, "5432"),
    ],
)
def test_wrong_endpoint(host, port, tmp_path):
    with pytest.raises(stage.Stop, match="direct host"):
        stage.endpoint(host, port, tmp_path)


def test_missing_ca(tmp_path):
    with pytest.raises(stage.Stop, match="Missing cluster CA"):
        stage.endpoint(HOST, "25060", tmp_path / "absent")


def test_revision_pin(monkeypatch, tmp_path):
    assert stage.reviewed_revision().get_heads() == ["0001_identity"]
    monkeypatch.setattr(stage, "MIGRATIONS", tmp_path)
    versions = tmp_path / "versions"
    versions.mkdir()
    (versions / "0001_identity.py").write_text("raise AssertionError")
    with pytest.raises(stage.Stop, match="content changed"):
        stage.reviewed_revision()
    (versions / "0002.py").touch()
    with pytest.raises(stage.Stop, match="revision set"):
        stage.reviewed_revision()


@pytest.mark.parametrize(
    "db,user,session",
    [
        ("production", stage.APP, stage.APP),
        (stage.DATABASE, stage.ADMIN, stage.APP),
        (stage.DATABASE, stage.APP, stage.ADMIN),
    ],
)
def test_wrong_login(db, user, session):
    conn = Mock()
    raw = conn.connection.driver_connection
    raw.pgconn.ssl_in_use = True
    raw.info.server_version = 170000
    conn.exec_driver_sql.return_value.one.return_value = (db, user, session)
    with pytest.raises(stage.Stop, match="database or login"):
        stage.verify_login(conn, stage.APP)
    conn.commit.assert_not_called()


def test_ambient_overrides_removed(monkeypatch):
    monkeypatch.setattr(stage.os, "environ", {})
    monkeypatch.setenv("PGSERVICE", "production")
    monkeypatch.setenv("PGHOSTADDR", "127.0.0.1")
    monkeypatch.setattr(stage.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "invalid")
    with pytest.raises(stage.Stop):
        stage.main()
    assert "PGSERVICE" not in stage.os.environ
    assert "PGHOSTADDR" not in stage.os.environ
