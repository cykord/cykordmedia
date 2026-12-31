import json
from hashlib import sha256

import pytest

from scripts import deploy_staging_auth as auth


def test_inventory_pin(tmp_path, monkeypatch):
    path = tmp_path / "inventory.json"
    data = dict(project="test", vpc="network", auth="identity", network="10.88.0.0/20")
    monkeypatch.setattr(auth, "TARGET_FILE", path)
    monkeypatch.setattr(
        auth, "TARGET_DIGEST", sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    )
    load = auth.targets.__wrapped__
    with pytest.raises(auth.Stop):
        load()
    path.write_text(json.dumps(data, indent=2))
    assert load() == auth.Targets(**data)
    for field in data:
        path.write_text(json.dumps({**data, field: "unexpected"}))
        with pytest.raises(auth.Stop):
            load()
