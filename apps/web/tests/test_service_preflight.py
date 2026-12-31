from unittest.mock import Mock, patch

import pytest

from scripts import service_preflight as gate

SUFFIX = "-do-user-123-0.k.db.ondigitalocean.com"


@pytest.mark.parametrize("restored", [True, False])
def test_cluster_pin(restored):
    allowed, denied = (gate.COPY, gate.SOURCE) if restored else (gate.SOURCE, gate.COPY)
    gate.check_host(allowed + SUFFIX, restored=restored)
    for wrong in (
        denied,
        allowed + "-extra",
        "cykord-staging-pg-drill-1230",
        "cykord-staging-pg-drill-1231",
        "localhost",
    ):
        with pytest.raises(gate.Stop):
            gate.check_host(wrong + SUFFIX, restored=restored)
    with pytest.raises(gate.Stop):
        gate.check_host(allowed + SUFFIX + ".example.org", restored=restored)


def test_private_fresh_run(tmp_path):
    tmp_path.chmod(0o700)
    gate.check_run(tmp_path)
    tmp_path.chmod(0o755)
    with pytest.raises(gate.Stop):
        gate.check_run(tmp_path)
    tmp_path.chmod(0o700)
    (tmp_path / "pitr-markers.json").touch()
    with pytest.raises(gate.Stop):
        gate.check_run(tmp_path)


@patch.object(gate.dr, "check_keycloak")
def test_realm_rejects_other_users_subject_and_integrations(check):
    db = Mock()
    rows = [
        ("master", "cykord-bootstrap", "a"),
        ("cykord-staging", "studio-demo", "b"),
        ("cykord-staging", "staging-operator", "c"),
    ]
    result = db.exec_driver_sql.return_value
    result.all.return_value = rows
    result.scalar_one.return_value = True
    gate.check_realm(db, "b")
    check.assert_called_once_with(db)
    with pytest.raises(gate.Stop):
        gate.check_realm(db, "c")
    result.scalar_one.return_value = False
    with pytest.raises(gate.Stop):
        gate.check_realm(db, "b")
    result.scalar_one.return_value = True
    rows.append(("master", "other", "d"))
    with pytest.raises(gate.Stop):
        gate.check_realm(db, "b")


def test_readonly_prompts(tmp_path, monkeypatch, capsys):
    home = tmp_path / "staging"
    home.mkdir()
    (home / "api-db-host").write_text(gate.SOURCE + SUFFIX)
    run = home / "run"
    run.mkdir(mode=0o700)
    monkeypatch.setattr(gate, "RUN", run)
    monkeypatch.setattr(gate.dr, "HOME", home)
    monkeypatch.setattr(gate.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(gate, "getpass", lambda prompt: "fixture-only")
    with (
        patch.object(gate.dr, "connection") as connect,
        patch.object(gate, "check_source", return_value="demo"),
        patch.object(gate, "check_realm") as check,
    ):
        gate.main()
    assert [call.args[2] for call in connect.call_args_list] == ["cykord_migrator", "keycloak_app"]
    assert all(call.args[4] is True for call in connect.call_args_list)
    assert check.call_args.args[1] == "demo"
    assert "fixture-only" not in capsys.readouterr().out
    assert not list(run.iterdir())
