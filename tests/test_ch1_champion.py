"""Positive proof and negative controls from development only.
Keep this test independent of whichever blind version is being evaluated."""

import sys
from pathlib import Path
from copy import deepcopy
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from basech import LOG, ROOT, batch, runs, read, lockfile
from independent import Archive
from independent_chapter import unpack
from witness import corroborate


@pytest.fixture(scope="module")
def winner():
    p = LOG / "champions" / "chap16" / "handover.json"
    meta = read(p)
    i = int(meta["validation"]["id"])
    q = read(lockfile(meta["version"]))
    tr = runs(meta["version"])[i]
    assert tr["entry"] == "entry" and not tr["diagnostic_stop"] and tr["status"] == "second_control"
    assert q["kind"] == "chapter-dev"
    data = (batch(meta["version"]) / tr["file"]).read_bytes()
    fact = unpack(data, tr, q["config"])
    assert fact["full"] and not fact["issues"]
    return meta, tr, fact, data, q["config"]


def test_whole_victory_is_independently_witnessed(winner):
    meta, tr, fact, data, conf = winner
    info = corroborate(Archive(ROOT), meta["version"], fact)
    assert info["frames"] == 31821 and info["decisions"] == 8620
    assert info["chest"] == [28832] and info["gate"] == [29520]
    assert info["control"]["t"] == 31821 and info["control"]["dx"] > 0.025
    assert info["actual_damage"] == {0: 1079.0, 1: 1080.0} and info["victory"] == 27492
    assert info["loss"] == info["restored"] == 118 and info["shield"] == 10
    assert info["sha"] == meta["validation"]["sample"] == tr["sha256"]
    assert info["chapter"] < info["frames"]
    assert fact["mid_clear"] and fact["mid_damage"] > 0
    assert info["rooms"] == 14 and info["gates"] == 14


def test_normal_finish_cannot_pass_without_middle_identity(winner):
    meta, tr, fact, data, config = winner
    shadow = deepcopy(config)
    shadow["mid"] = []
    shadow["identify_mid"] = False
    independent = unpack(data, tr, shadow)
    assert independent["kill"] and independent["response"] == 31821
    assert not independent["mid_clear"] and not independent["full"]


def test_registered_practice_kill_never_counts_as_a_natural_start():
    r = read(LOG / "results" / "boss07" / "steps.json")
    assert len(r) == 2
    assert all(x["kill"] and x["response"] and x["practice"] and not x["full"] for x in r)


def test_death_evidence_even_when_actor_removed():
    import csv

    records = LOG / "exchanges" / "chap16" / "damage.csv"
    with records.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    truth = read(LOG / "results" / "chap16" / "steps.json")
    for x in truth:
        match = [m for m in rows if int(m["id"]) == x["id"]]
        assert sum(float(m["loss"]) for m in match) == pytest.approx(x["loss"])
        if x["status"] == "dead":
            assert int(match[-1]["tick"]) == x["frames"]
