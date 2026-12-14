"""V5.1.1 only. Reuse the immutable V5.1 environment and audits."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "calibration/v51"))
from common51 import (
    OUT as V51,
    CFG as C51,
    LOW,
    read,
    write,
    sha,
    keyhash,
    csvread,
    csvout,
    rows,
    now,
    manifest,
    validate,
    verify as previous,
)

OUT = ROOT / "reports-v5.1.1"
CFG = ROOT / "configs/v5.1.1"
ARMS = ("active", "hold_active", "key_gate", "near", "nearest_live", "opening")


def verify(phase):
    previous()
    spec = read(OUT / (phase + "-lock.json"))
    validate(spec["files"])
    return spec


def check_session(phase):
    lock = verify(phase)
    m = read(OUT / phase / "session.json")
    assert m["started"] > lock["locked"] and m["freeze"] == sha(OUT / (phase + "-lock.json"))
    assert m["actor"] == m["actor_after"] == sha(LOW)
    assert all(m[k] for k in ("save_unchanged", "matched", "removed", "game_exited", "isolated"))
    assert m["selectors"] == m["selectors_after"] == lock["selectors"]
    return m
