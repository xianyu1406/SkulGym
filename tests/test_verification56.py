"""Independent checks on the archived edge cases, disjoint cohorts and simulation masks."""

import sys, gzip, json
from pathlib import Path
import numpy as np
import pytest

folder = str(Path(__file__).resolve().parents[1] / "calibration/v56")
sys.path.insert(0, folder)
from common56 import *
from ledger56 import account
from branch56 import branches
from allocation56 import design
from safety56 import risk_only
from extra56 import additional
from history56 import legacy_alerts

sys.path.remove(folder)


@pytest.mark.parametrize(
    "index,tick,loss,healing,excess,shield",
    [(4, 2375, 3.0, 0.0, 7.0, 0.0), (38, 1934, 0.0, 0.0, 0.0, 4.0)],
)
def test_frame_reconstruction(index, tick, loss, healing, excess, shield):
    for r in stream(V55 / "S1" / f"{index:04}.jsonl.gz"):
        if "state" not in r:
            continue
        if r["state"]["frame"] == tick:
            v = account(prev, r["state"])
            assert (v["damage"], v["heal"], v["overflow"], v["shield"]) == (
                loss,
                healing,
                excess,
                shield,
            )
            assert v["residual"] == 0 and len(v["contacts"]) == 1
            return
        prev = r["state"]
    pytest.fail("missing mandatory edge")


def test_natural_assignment_separation():
    design_now = design()
    assignments = [{n for n, k in v} for v in design_now.values()]
    assignments.extend(
        [
            {a["seed"] for a in extra}
            for extra in (risk_only(), additional(), read(OUT / "pilot-order.json"))
        ]
    )
    for i, a in enumerate(assignments):
        for b in assignments[i + 1 :]:
            assert not a & b
    assert len({m for z, m in design_now["blind"]}) == 3
    assert len(design_now["blind"]) == 15 and len(assignments[-2]) == 11


def test_legacy_guard_does_not_alert_before_observation():
    s = dict(
        blocked=False,
        grounded=False,
        hp=100,
        vx=0,
        vy=-3,
        footX=0,
        footY=2,
        bodyHeight=1,
        rays=[2.5] * 16,
    )
    assert not legacy_alerts(s, {})
    result = legacy_alerts(s, {33: [(7.0, 0.45, 0.0)]})
    assert ("height_only_surface", 33) in result and ("point_surface", 33) not in result
    s["rays"][12] = 15
    assert ("height_only_surface", 33) not in legacy_alerts(s, {33: [(7.0, 0.45, 0.0)]})


def test_forked_trajectories():
    data = [x for x in csvread(OUT / "local.csv") if int(x["eligible"])][:32]
    y = branches(data, "cpu", 4).numpy()
    assert y.shape == (32, 4, 6, 7)
    np.testing.assert_array_equal(y[:, 0, :, 1], np.repeat(y[:, 0, :1, 1], 6, axis=1))
    np.testing.assert_allclose(
        y[:, 0, 0, 0], [float(q["travel"]) for q in data], atol=0.061, rtol=0.0
    )
    assert np.all(y[:, :, :, 3] <= y[:, :, :, 4])
    np.testing.assert_array_equal(y, branches(data, "cpu", 4).numpy())


def test_manifest_is_read_only():
    manifest = read(OUT / "v55-snapshot.json")
    for name in ("episodes", "contacts", "health"):
        p = V55 / "results" / (name + ".csv")
        assert sha(p) == manifest[p.relative_to(ROOT).as_posix()]
