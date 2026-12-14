"""Negative controls for resource and end-of-chapter evidence."""

import sys
from pathlib import Path
import json
import gzip
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from independent_chapter import unpack
from basech import batch, runs, CONF, read
from independent import health


@pytest.mark.parametrize("phase,index", [("park02", 1), ("park02", 3), ("cast01", 0)])
def test_single_room_cannot_count_as_chapter(phase, index):
    task = runs(phase)[index]
    data = (batch(phase) / task["file"]).read_bytes()
    record = unpack(data, task, read(CONF / "chapter.json"))
    assert not record["full"]
    assert not record["entry"]
    assert (0, "not chapter entry") in record["issues"]
    assert record["response"] is None and not record["kill"]
    if phase == "park02":
        proof = record["gateproof"][0]
        assert proof["skipped_grave"]
        assert all(z[-1] == 0 and z[-2] for z in proof["bone_ticks"])
        assert sum(z[2] - z[1] for z in proof["bone_ticks"]) == 5
        assert proof["explanation"].startswith("positive bone receipts")


def test_bone_gain_without_contact_is_reported():
    t = runs("cast01")[0]
    raw = gzip.decompress((batch("cast01") / t["file"]).read_bytes()).splitlines()
    assert json.loads(raw[-1])["kind"] == "frame"
    changed = False
    for i in range(len(raw) - 1, 0, -1):
        r = json.loads(raw[i])
        if r["kind"] != "frame":
            continue
        if not changed and not r["arrived"]:
            continue
        r["state"]["bones"] += 1
        raw[i] = json.dumps(r, separators=(",", ":")).encode()
        changed = True
        break
    assert changed
    check = unpack(gzip.compress(b"\n".join(raw)), t, read(CONF / "chapter.json"))
    assert not check["full"]
    assert any("resource discontinuity" == why for _, why in check["issues"])


def test_missing_health_receipt_not_credited():
    a = {"playerId": 2, "hp": 30, "taken": 10}
    b = a | {"hp": 30, "taken": 13, "events": []}
    result, *_ = health(a, b)
    assert result["unresolved"] == 3 and result["heal"] == 0 and result["loss"] == 0
