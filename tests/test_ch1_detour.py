"""Sanity check the new directional escape with no map identifiers."""

from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from terrain import Graph, Deck, Link
from advance import Corridor


@pytest.mark.parametrize("dx,dy", [(0, 0), (14.5, -16.5), (-31.0, 5.5)])
def test_tall_obstacle_uses_side_step(dx, dy):
    g = Graph()
    src = Deck(dx - 2, dx + 3, dy, 1)
    mid = Deck(dx - 3, dx - 1, dy + 3, 2)
    high = Deck(dx - 4, dx - 2, dy + 6, 2)
    g.nodes = [src, mid, high]
    g.current = src
    g.wall[round(10 * (dx + 3))] = {round(10 * (dy + i * 0.3)) for i in range(0, 21)}
    e = Corridor(SimpleNamespace(g=g))
    s = dict(footX=dx, footY=dy, rays=[3.0] + [16.0] * 15)
    p = e.beyond(s, 100, dict(x=dx + 14, y=dy + 1), g.search(dx, 100))
    assert p and p[0].target < dx and p[-1].dst == high


def test_high_wall_and_lower_goal_use_reverse_edge():
    g = Graph()
    n = Deck(-5, 2, 0, 1)
    m = Deck(-10, -5, -3, 1)
    g.nodes = [n, m]
    g.current = n
    g.wall[20] = set(range(-1, 67))
    c = Corridor(SimpleNamespace(g=g))
    p = c.beyond(
        dict(footX=0.0, footY=0.0, rays=[2] + [16] * 15),
        61,
        dict(x=11.0, y=-5.0),
        g.search(0.0, 61),
    )
    assert p and p[0].mode == "fall" and p[0].depart < 0
