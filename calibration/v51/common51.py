"""Frozen dependencies and version-separated experiment paths."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "calibration/v5"))
from shared5 import read, write, csvout, csvread, sha, manifest, validate, now, keyhash, rows

OLD = ROOT / "reports-v5"
CFG = ROOT / "configs/v5.1"
OUT = ROOT / "reports-v5.1"
LOW = OLD / "model/actor.npz"
DIGEST = "41c8cdf6b24d8e73caf78aff2de8322b7c8626c553ac002dbad53c114f70401a"
POLICIES = ("near", "far", "nearest_live", "low_hp", "warning", "opening", "active", "guard")


def verify_low():
    import numpy as np

    if sha(LOW) != DIGEST:
        raise ValueError("low actor changed")
    with np.load(LOW, allow_pickle=False) as z:
        assert z["w0"].shape == (96, 80) and not z["w0"][:, 72:].any()
        return dict(z)


def verify():
    spec = read(OUT / "freeze.json")
    validate(spec["files"])
    verify_low()
    return spec
