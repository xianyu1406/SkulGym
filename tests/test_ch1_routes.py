"""Historical, causal and numerical checks without launching a client."""

import sys
from pathlib import Path
import copy
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from brain import Brain, make_runner
from terrain import Graph, Deck
from basech import PREV, prior_trials, read, stream, csvread, LOG
from grade import stats
from inspectch import sample


@pytest.mark.parametrize(
    "family,index",
    [("dev", 13), ("testseen", 0), ("chain", 2), ("chain", 4), ("novelchain", 5), ("strict", 3)],
)
def test_old_scores(family, index):
    ref = next(
        q
        for q in csvread(PREV / "results/episodes.csv")
        if q["phase"] == family and int(q["id"]) == index
    )
    scored = stats(family, prior_trials(family)[index], True)["episodes"][0]
    for k in (
        "success",
        "loss",
        "heal",
        "shield",
        "overflow",
        "kills",
        "stall",
        "weighted",
        "death",
    ):
        assert scored[k] == float(ref[k]), (k, scored[k], ref[k])


def test_directional_search():
    g = Graph()
    left = Deck(-4, 3, 0, 1)
    raised = Deck(3, 7, 3, 1)
    high = Deck(7, 11, 6, 1)
    g.current = left
    g.nodes = [left, raised, high]
    paths = g.search(0, 0)
    path = paths[high][2]
    assert [q.mode for q in path] == ["rise", "rise"]
    assert path[0].src == left
    g.current = high
    assert g.search(10, 0)[left][2][0].mode == "fall"


def test_platform_crossing_and_wall():
    g = Graph()
    top = Deck(0, 8, 4, 2)
    bottom = Deck(0, 8, 1, 1)
    g.current = top
    g.nodes = [top, bottom]
    assert g.edge(top, bottom, 4, 10).mode == "drop"
    g.wall[0].add(45)
    g.wall[80].add(45)
    solid = top._replace(kind=1)
    assert g.edge(solid, bottom, 4, 10) is None


def test_upper_landing_and_timing():
    g = Graph()
    assert not g.pending
    g.current = Deck(0, 4, 2, 1)
    g.nodes = [g.current, Deck(6, 9, 2, 2)]
    edge = g.search(1, 8)[g.nodes[1]][2][0]
    assert edge.mode == "bridge"
    s = dict(footX=3.0, footY=2.0, hp=100)
    for t in (12, 60):
        g.start(s, t, edge, {"uid": -t})
        g.arrive(s, t + 31)
    assert g.ban[edge.key()] > 91
    assert g.edge_errors[edge.key()] == 2


def test_input_boundary():
    controllers = [Brain("probe"), Brain("probe")]
    for t, s, _, r in sample("dev", 16):
        if t >= 300:
            break
        z = copy.deepcopy(s)
        z.update(seed=0, map="unseen", path=-99, node=-99, stage=-99)
        if t == 0:
            for c, a in zip(controllers, [s, z]):
                c.observe(a, t)
        if t % 4 == 0:
            assert controllers[0].act(s, t) == controllers[1].act(z, t)
        for c in controllers:
            c.tick(s, r["state"], t + 1)
    assert not controllers[0].g.pending or controllers[0].g.pending["t"] < 300
    controllers[0].reset_area()
    assert (
        not controllers[0].g.nodes
        if hasattr(controllers[0].g, "nodes")
        else not controllers[0].g.samples
    )
    assert not controllers[0].g.risk


def test_raw_evidence_inherits_a():
    worker = None
    for t, s, d, r in sample("testseen", 6):
        if t >= 300:
            break
        if worker is None:
            worker = make_runner("A", s, 1, 3800)
        actual, key = worker.select()
        assert r["key"] == key
        if actual:
            assert actual["code"] == d["code"] and actual.get("slot") == d.get("slot")
        event, stop = worker.tick(key, r["state"])
        assert not stop and r["ledger"] == event["ledger"]


def test_focus_cases():
    records = csvread(LOG / "initial-windows.csv")
    assert len(records) == 7
    assert all(r["input_mask"] == r["wire"] and int(r["observed"]) == 90 for r in records)
