"""Local fixtures check state boundaries. No synthetic trace is scored or saved."""

import sys
from pathlib import Path
import copy
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from chapter import (
    Director,
    opening,
    guard,
    view,
    reply,
    control,
    signature,
    inv,
    Commerce,
    category,
)
from basech import ROOT, stream, PREV
from inspectch import sample
from grade import mask


def fixture():
    # The older sensor has no per-event arrays. Supply empty current fields
    # in this schema-only unit fixture; never present it as a live measurement.
    s = next(sample("cast01", 1, None))[1].copy()
    old = next(stream(ROOT / "reports-v2/raw/000-idle.jsonl.gz"))["state"]
    s.update(old)
    s.update(
        events=[],
        orbs=[],
        localSurface=[],
        enemyIds=[],
        enemyAction=[],
        enemyShields=[],
        enemyBoxes=[],
    )
    return s


def reset(s):
    return Director(s, dict(arm="burst", entry="entry", panel="unit"))


def test_no_future_or_assigned_identity():
    s = fixture()
    assert opening(s)
    a = reset(s)
    d, k = a.select()
    assert d["task"] == "exit" and d["code"] != 98
    assert all(
        k not in view(s)
        for k in ("route", "path", "seed", "node", "map", "exitTypes", "stage", "room", "bossKills")
    )
    assert all(s["map"] not in n for n in view(s)["objectNames"])
    ss = s | dict(seed=919079, route=[], exitTypes=[], map="changed")
    assert not opening(ss)
    b = reset(s)
    b.prev = ss
    assert b.select() == (d, k)
    assert reset(s | dict(node=1)).select() == (d, k)


@pytest.mark.parametrize(
    "field,value",
    [
        ("difficulty", 0),
        ("rookie", True),
        ("hp", 99),
        ("gold", 1),
        ("path", 1),
        ("items", ["A"]),
        ("stage", 1),
        ("frame", 10),
        ("nextSkull", "alt"),
        ("revives", 1),
    ],
)
def test_opening_rejects_partial_runs(field, value):
    assert not opening(fixture() | {field: value})


def test_real_gate_room_not_entry():
    assert not opening(next(sample("cast01", 1, None))[1])


def test_held_control_is_not_a_pass():
    s = fixture()
    assert not reply(s, s, 2)
    q = s | dict(held=2, footX=s["footX"] + 0.07, blocked=False, dialogue=False, dt=0.016666)
    assert reply(s, q, 2)
    assert not reply(s, q | dict(blocked=True), 2)
    assert not reply(s, q | dict(held=1), 1)
    assert not reply(s, q | dict(dialogue=True), 2)


def test_stop_before_any_chapter_two_commands():
    s = fixture()
    d = reset(s)
    d.foreign = 42
    d.t = 43
    d.prev = s | dict(
        chapter="Chapter2",
        room=s["room"] + 1,
        map="next",
        dialogue=False,
        blocked=False,
        dt=0.016666,
    )
    rec, key = d.select()
    assert rec["task"] == "chapter_response" and key in (1, 2)
    assert not d.keys
    sign = 1 if key == 2 else -1
    after = d.prev | dict(
        footX=s["footX"] + sign * 0.09,
        x=s["x"] + sign * 0.09,
        frame=s["frame"] + 1,
        unityFrame=s["unityFrame"] + 1,
        held=key,
    )
    event, end = d.tick(key, after)
    assert end == "second_control" and event["responsive"] and d.received == 44


def test_actions_restricted():
    for unsafe in (3, 12, 512, 4096 + 512, 1 << 18):
        with pytest.raises(ValueError):
            guard(10000 + unsafe)
    assert guard(98) == 2048


def test_shop_confirmation_is_receipt_based():
    s = fixture() | dict(gold=123, hp=35)
    shop = Commerce()
    o = dict(
        name="Restaurant/Interaction",
        category="Restaurant",
        gate=False,
        active=True,
        interactive=True,
        dx=1,
        dy=0,
    )
    assert category(o) == "food"
    assert shop.target(s, [o], 3) == ("supply", o | {"purchase": "food"})
    shop.mark(s, 3, o)
    shop.observe(s, 5)
    assert not shop.outcomes
    shop.observe(s | dict(gold=23, hp=65), 10)
    assert shop.outcomes[0]["confirmed"] == 10
    assert not shop.target(s, [o], 12)[0]


def test_load_gap_is_not_a_chapter_crossing():
    # Negative control for an early map label and still-locked character.
    s = fixture()
    d = reset(s)
    d.pending = dict(t=0, before=inv(s), room_before=s["room"])
    d.zone.last_exit = 0
    for tick, (phase, label, idx) in enumerate(
        [("Chapter1", "", 1), ("Chapter2", "new_map", 1), ("Chapter2", "new_map", 2)], start=1
    ):
        plan, k = d.select()
        assert k == 0
        entry = dict(
            s,
            chapter=phase,
            map=label,
            room=idx,
            frame=tick,
            unityFrame=s["unityFrame"] + tick,
            held=0,
            blocked=True,
            dt=0,
        )
        ev, stop = d.tick(k, entry)
        assert not stop
        if idx == 1:
            assert d.leg == 1 and not ev["arrived"] and d.foreign is None
        else:
            assert d.leg == 2 and ev["arrived"] and d.foreign == 3
    assert d.received is None
