"""Projection of live traces onto skulgym.combat.FEATURES. No internal clocks, future samples or labels."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from controls import shared_real

# Use the pure NumPy interface without importing the other project's skulgym.
sys.path.append(str(Path(__file__).resolve().parents[2] / "src/skulgym/first_hit"))
from interface import Binding


def live_policy(states, indices=None, targets=None, *, scene="auto", binding=None):
    shared, valid = shared_real(states, indices)
    rows = np.arange(len(states)) if indices is None else np.array(indices)
    bound = binding if binding is not None else Binding.bind(states[0], scene, targets)
    extra = np.full((len(rows), 14), np.nan)
    for j, i in enumerate(rows):
        s = states[i]
        if s.get("maxHp", 0) > 0:
            extra[j, 0] = s["hp"] / s["maxHp"]
        if s.get("skill1") == "SkullThrowing":
            extra[j, 1] = s.get("skill1Cd")
            extra[j, 3] = s.get("skill1Ready")
        if s.get("skill2") == "Rebone":
            extra[j, 2] = s.get("skill2Cd")
            extra[j, 4] = s.get("skill2Ready")
        x, y = s["x"], s["y"]
        if s.get("hasLooseHead"):
            extra[j, 5:7] = (s["looseX"] - x, s["looseY"] - y)
        for orb in s.get("orbs", []):
            if orb["src"] == s.get("playerId") and "SkulHead" in orb["name"]:
                extra[j, 5:7] = (orb["x"] - x, orb["y"] - y)
            elif "Arrow" in orb["name"] and np.isnan(extra[j, 11]):
                extra[j, 11:14] = (orb["x"] - x, orb["y"] - y, orb["vx"] * 60)
        for slot in range(2):
            target = bound.get(s, slot)
            if target is not None:
                extra[j, 7 + 2 * slot : 9 + 2 * slot] = target[1:3]
    ok = np.isfinite(extra)
    return np.column_stack([shared, np.where(ok, extra, 0)]).astype(np.float32), np.column_stack(
        [valid, ok]
    )
