"""Synthetic unit fixtures never enter an experimental result table."""

import sys, inspect, copy
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from basech import CFG, read, ROOT, LOG, PREV, prior_trials, HARD, CONF
from grade import mask, gates
from selection import order
from episode55 import Run
from instant import Expanded
from flight import forward, features, control, CHOICES
import numpy as np


def fixture():
    records = []

    def push(panel, f, seed, win):
        for arm in ["A", "candidate"]:
            ok = int(win)
            records.append(
                dict(
                    panel=panel,
                    room=f + "(Clone)",
                    seed=seed,
                    success=ok,
                    death=0,
                    weighted=ok * 41,
                    frames=3276,
                    arm=arm,
                    start_signature=f,
                )
            )

    for i, (k, m) in enumerate(read(CFG / "cohorts.json")["regress"]):
        push("historical", m[:2], k, i < 5)
    push("loop", "07", 1, 0)
    for i, h in enumerate(HARD):
        for j in range(3):
            push("fall" if i < 3 else "lower", h, 2 + i * 3 + j, j == 0 or i % 3 == 0 and j < 2)
    for i, h in enumerate(["a", "b", "c"]):
        for j in range(5):
            push("untrained", h, 22 + i * 5 + j, j < 3)
    for j in range(10):
        push("pair", str(j % 4), 40 + j, j < 5)
    return records


def test_gate_thresholds():
    data = fixture()
    valid = gates(data, "candidate")
    assert valid["passed"] and valid["historical"]["candidate"]["success"] == 5
    assert valid["fall"]["candidate"]["success"] == 4
    assert valid["untrained"]["candidate"]["success"] == 9
    assert valid["pair"]["candidate"]["success"] == 5


@pytest.mark.parametrize("panel", ["historical", "untrained", "lower", "fall", "pair"])
def test_one_fewer_fails(panel):
    data = fixture()
    bad = next(q for q in data if q["arm"] == "candidate" and q["panel"] == panel and q["success"])
    bad.update(success=0, technical=1, weighted=0)
    assert not gates(data, "candidate")["passed"]
    data.remove(bad)
    assert not gates(data, "candidate")["passed"]


def test_coverage_and_comparison():
    rows = fixture()
    for q in rows:
        if q["panel"] == "lower" and q["arm"] == "candidate":
            q["success"] = int(q["room"].startswith(("09", "21")))
    assert not gates(rows, "candidate")["lower"]["passed"]
    rows = fixture()
    next(r for r in rows if r["panel"] == "pair" and r["arm"] == "candidate" and not r["success"])[
        "death"
    ] = 1
    assert not gates(rows, "candidate")["passed"]
    rows = fixture()
    next(r for r in rows if r["panel"] == "untrained" and r["arm"] == "A" and not r["success"])[
        "success"
    ] = 1
    assert not gates(rows, "candidate")["passed"]


def test_skill_mapping():
    assert [mask(k) for k in range(12, 18)] == [128, 129, 130, 256, 257, 258]
    assert mask(96) == 24 and mask(97) == 8 and mask(98) == 2048
    assert inspect.getsource(Expanded.tick).replace("mask(", "wire54(") == inspect.getsource(
        Run.tick
    )
    assert mask(10) == 65


def test_flight_transfer():
    weights = dict(np.load(CONF / "flight01.npz"))
    q = forward(features(4.6, 3.0, 5, 6, 2, True, 1.5, 90), weights)
    assert np.isfinite(q).all() and q.shape == (40,)
    index = CHOICES.index((3.0, 3.0, 2, 16))
    assert control(1.5, 0.0, 4.0, True, False, 28, 0, index, 2.0) == "double"
    assert control(1.5, -0.92, 3.0, True, True, 41, 0, index, 0.04) == "boost"
    assert control(1.5, -0.92, 3.0, False, True, 41, 0, index, 0.04) == "guide"
    assert control(1.0, -0.92, 3.0, True, True, 12, 1, index, 3.0) == "guide"
    assert control(0.0, -0.92, 3.0, True, True, 16, 1, index, 3.0) == "boost"


def test_frozen_ranking():
    rows = fixture()
    assert order(rows, list(("A", "candidate")))["winner"] == "A"
    next(q for q in rows if q["panel"] == "fall" and q["arm"] == "A" and q["success"])[
        "success"
    ] = 0
    assert order(rows, list(("A", "candidate")))["winner"] == "candidate"
