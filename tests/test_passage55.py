"""Local platform failure diagnostics, including independent Rust and GPU validation."""

import sys
from pathlib import Path
import numpy as np
import torch
import pytest
from skulgym.room.passage import LIB, Passage
from skulgym import layout as L


def test_empty_passage_rejected():
    with pytest.raises(ValueError):
        Passage([[[0, 0, 0, 0]]], [[[1, 1, 3]]], "cpu")


def test_ceiling_blocks_upward_movement_only():
    obstacles = [[[9900, 14100, 2750, 3800]], [[0, 0, 0, 0]]]
    course = Passage([[[0, 0, 0, 0]]] * 2, obstacles, "cpu")
    initial = course.save()
    lim = 0
    for t in range(30):
        hit = course.tick(torch.tensor([3, 3]) if t == 0 else torch.zeros(2, dtype=torch.int64))
        lim = max(lim, int(hit[0, 2]))
        assert int(course.s[0, L.Y]) <= 2750 - 854
    assert lim == 2750
    assert course.s[0, L.Y] < course.s[1, L.Y]
    course.restore(initial)
    torch.testing.assert_close(course.save(), initial)


def test_solid_from_either_direction():
    blocks = [[[12900, 15100, 100, 4000]], [[8900, 11100, 100, 4000]]]
    c = Passage([[[0, 0, 0, 0]]] * 2, blocks, "cpu")
    sides = set()
    for _ in range(30):
        events = c.tick(torch.tensor([2, 1]))
        sides.update(events[:, 0].tolist())
    assert {-1, 1} <= sides
    assert c.s[0, L.X] == 12900 - 268 and c.s[1, L.X] == 11100 + 268


def test_only_lower_path_clears_suspended_wall():
    blocks = [[[12600, 14600, 4200, 11900]]] * 2
    c = Passage([[[9500, 12600, 6000, 1]]] * 2, blocks, "cpu")
    c.s[:, L.Y] = 6000
    c.s[:, L.GROUND] = 1
    for i in range(100):
        c.tick(torch.tensor([5 if i in (0, 20) else 2, 96 if i == 0 else 2]))
    assert c.s[0, L.X] <= 12332 and c.s[1, L.X] > 15000 and c.s[1, L.Y] == 0


@pytest.mark.skipif(
    not (torch.cuda.is_available() and LIB.exists()), reason="compiled Rust and GPU required"
)
def test_three_way_course_equality():
    here = str(Path(__file__).resolve().parents[1] / "calibration" / "v55")
    sys.path.insert(0, here)
    try:
        from course55 import diagnostic
    finally:
        sys.path.remove(here)
    stats, bank = diagnostic(96, 55194, cross=True)
    assert len(stats) == 6
    assert stats[1]["arrived"] > stats[0]["arrived"]
    assert stats[3]["arrived"] > stats[2]["arrived"]
