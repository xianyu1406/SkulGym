import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from exit_surface import SameDeck
from scoped_exit import VerticalTransfer
from ascent import Ascent
from terrain import Graph
from inspectch import sample
from types import SimpleNamespace as Unit
from journey import view


def test_visible_exit_on_current_surface_wins():
    g = Graph()
    for t, s, d, e in sample("chap15", 1, None):
        if t < 2662:
            continue
        g.trace(s, t)
        if t != d["t"]:
            continue
        g.update(s, t)
        if t == 4874:
            assert d["task"] == "exit" and d["nav"] == "to_edge" and d["base"] == 2
            assert d["object"]["dx"] < -7
            action = SameDeck().route(view(s), t, d, Unit(g=g))
            assert action == (1, "same_deck_exit")
            assert SameDeck().route(view(s) | dict(cleared=False), t, d, Unit(g=g)) is None
            return
    raise AssertionError("expected gate case not found")


def test_no_oscillation_at_high_exit_option_boundary():
    z = VerticalTransfer()
    # A sub-double-jump step should be ignored independent of azimuth.
    for h in (0, 1.25, 3.095, 4.68):
        for dx in (-17.25, -16.89, -2.1, 0, 16.89, 17.25):
            assert z.guide({}, 100, {}, None, dict(dx=dx, dy=h)) is None
    assert z.guide({}, 100, {}, None, dict(dx=16.2, dy=8.6)) is None
