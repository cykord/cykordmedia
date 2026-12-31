from secrets import token_hex
from uuid import uuid4

import pytest
from app.storage import PrivateStorage


def test_private_grants(caplog):
    actor, project, version = uuid4(), uuid4(), uuid4()
    signed = {}
    secret = token_hex()

    def sign(key, lifetime):
        signed[key] = lifetime
        return "https://storage.invalid/" + key + "?grant=" + secret

    storage = PrivateStorage(
        lambda user, item: project if (user, item) == (actor, version) else None,
        sign,
    )
    with pytest.raises(PermissionError):
        storage.download(uuid4(), version)
    with pytest.raises(PermissionError):
        storage.download(actor, uuid4())
    for ttl in (0, 121):
        with pytest.raises(ValueError):
            storage.download(actor, version, ttl)
    assert not signed
    grant = storage.download(actor, version)
    assert signed == {f"projects/{project}/versions/{version}": 60}
    assert secret in grant.url
    assert secret not in caplog.text + repr(grant)
