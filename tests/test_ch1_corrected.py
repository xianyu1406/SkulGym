"""Regression of gate01 failures. No access to any later experimental group."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from basech import CONF, PREV, LOG, read
from inspectch import sample
from terrain import Graph, Deck
from brain import Chosen
from advance import Corridor
from defensive import predictions
from types import SimpleNamespace


def test_keep_descent_even_if_both_sides_are_walls():
    graph = Graph()
    graph.current = Deck(-0.8, 0.8, 0, 2)
    graph.nodes = [graph.current, Deck(0.8, 4, 1, 1)]
    graph.wall[8] = {3, 4, 5}
    graph.wall[-8] = {2, 4, 8}
    c = Corridor(SimpleNamespace(g=graph, continue_high=True, upgrade=True))
    observation = dict(footX=0.0, footY=0.0, rays=[1.0] * 16)
    request = dict(x=10.0, y=-11.0, dy=-11.0, dx=10.0)
    assert c.evaluate(observation, 1300, request, {}, None) is None


def test_whole_actor_tracks_current_capacity():
    agent = Chosen("pathguard")
    src = next(sample("cast01", 1, None))[1]
    agent.observe(src, 0)
    assert agent.cap_seen == src["maxHp"]
    agent.observe(src | dict(maxHp=125.0), 1)
    assert agent.cap_seen == 125.0
    agent.reset_area()
    assert not agent.heal_ticks


def test_prediction_requires_motion_not_map_number():
    q = read(CONF / "phasepriors.json")["profiles"]
    for t, s, d, e in sample("dev01", 2, None):
        if t == 120:
            alert = predictions(s, q)
            assert alert
            assert alert == predictions(s | dict(seed=None, room=None, map="unknown", node=None), q)
            assert not predictions(s | dict(enemyMotionClips=[""] * len(s["enemyIds"])), q)
            return
    raise RuntimeError("source record not found")
