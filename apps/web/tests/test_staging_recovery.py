import json
from datetime import UTC, datetime
from unittest.mock import Mock, patch

import pytest

from scripts import staging_recovery as drill

SOURCE = "cykord-staging-pg-do-user-123-0.b.db.ondigitalocean.com"
COPY = SOURCE.replace("cykord-staging-pg", drill.COPY)


@pytest.mark.parametrize("host", [SOURCE, COPY + ".example.com", "localhost", COPY + ",localhost"])
def test_wrong_copy(host):
    with pytest.raises(drill.Stop):
        drill.target(host, SOURCE)


def test_copy():
    drill.target(COPY, SOURCE)
    with pytest.raises(drill.Stop):
        drill.target(COPY, COPY)


def test_marker_sequence(tmp_path, monkeypatch):
    state = tmp_path / "state"
    monkeypatch.setattr(drill, "STATE", state)
    db = Mock()
    now = datetime.now(UTC)
    db.exec_driver_sql.return_value.scalar_one.return_value = now
    with (
        patch.object(drill, "verify_objects"),
        patch.object(drill, "check_identity"),
        patch.object(drill.time, "sleep"),
        patch.object(drill, "markers", return_value=["recovery.before", "recovery.after"]),
    ):
        drill.mark(db)
        with pytest.raises(FileExistsError):
            drill.mark(db)
    assert db.commit.call_count == 2
    assert [c.args[1]["action"] for c in db.execute.call_args_list] == [
        "recovery.before",
        "recovery.after",
    ]
    assert json.loads(state.read_text())["point"] == now.replace(microsecond=0).isoformat()


def test_runtime_uses_only_granted_tables():
    db = Mock()
    rows = db.execute.return_value.scalars.return_value
    rows.all.return_value = ["users.read_self"]
    drill.check_runtime(db)
    assert "identity.roles " not in str(db.execute.call_args.args[0])
    for values in ([], ["users.read_self", "users.manage"]):
        rows.all.return_value = values
        with pytest.raises(drill.Stop):
            drill.check_runtime(db)
