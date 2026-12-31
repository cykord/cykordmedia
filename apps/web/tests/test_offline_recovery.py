from uuid import uuid4

import pytest

from scripts.offline_recovery import check_target, receipt


def test_receipt_is_exclusive(tmp_path):
    rid = uuid4().hex
    out = receipt(tmp_path, rid)
    (out / "prior").write_text("preserve")
    with pytest.raises(FileExistsError):
        receipt(tmp_path, rid)
    assert (out / "prior").read_text() == "preserve"
    with pytest.raises(ValueError):
        receipt(tmp_path, "../wrong")


def test_only_unique_copy_allowed():
    rid = uuid4().hex
    src = f"dr-{rid}-source"
    copy = f"dr-{rid}-copy"
    inventory = [("a", src), ("b", copy)]
    check_target(rid, "a", "b", inventory)
    for target, rows in [
        ("a", inventory),
        ("c", inventory),
        ("b", []),
        ("b", inventory + [("c", copy + "-second")]),
        ("b", [("b", src), ("a", copy)]),
        ("b", [("a", src), ("b", copy + "-other")]),
    ]:
        with pytest.raises(ValueError):
            check_target(rid, "a", target, rows)
