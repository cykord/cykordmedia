from hashlib import sha256
from unittest.mock import Mock

import check_staging_storage as stage
import pytest

BUCKET = "synthetic-staging"


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.setattr(stage, "BUCKET_PIN", sha256(BUCKET.encode()).hexdigest())
    client = Mock()
    client.list_objects_v2.return_value = {"KeyCount": 0}
    for name in ("r2_client", "r2_signer", "exercise"):
        monkeypatch.setattr(stage, name, Mock())
    stage.r2_client.return_value = client
    return client


def test_separate_keys(probe):
    stage.check("a" * 32, BUCKET, ("read", "s1"), ("write", "s2"))
    stage.r2_signer.assert_called_once_with("a" * 32, BUCKET, "read", "s1")
    stage.r2_client.assert_called_once_with("a" * 32, BUCKET, "write", "s2")
    stage.exercise.assert_called_once_with(BUCKET, probe, stage.r2_signer.return_value)
    assert probe.list_objects_v2.call_count == 2


@pytest.mark.parametrize(
    "bucket,writer",
    [
        ("cykord-media-phase01-test", ("w", "s2")),
        (BUCKET, ("read", "s2")),
        (BUCKET, ("w", "s1")),
    ],
)
def test_no_reuse(probe, bucket, writer):
    with pytest.raises(ValueError):
        stage.check("a" * 32, bucket, ("read", "s1"), writer)
    stage.r2_client.assert_not_called()


@pytest.mark.parametrize("counts", [[1], [0, 1]])
def test_empty_before_and_after(probe, counts):
    probe.list_objects_v2.side_effect = [{"KeyCount": n} for n in counts]
    with pytest.raises(RuntimeError):
        stage.check("a" * 32, BUCKET, ("read", "s1"), ("write", "s2"))
    assert stage.exercise.call_count == len(counts) - 1
