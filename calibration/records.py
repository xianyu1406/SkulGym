"""Read-only trace validation. Verify hashes and the precommitted split."""

import gzip
import hashlib
import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from controls import SCHEMA, buttons16, mask

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "reports-v2"
PLAN = ROOT / "calibration/plan.json"
PLAN_SHA = "211c9a92bd655014743d41dbf38ea8c50391077c8914195dd90893880fb46420"


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


def step_keys(keys):
    # A held impulse retains the direction but emits no new press edge.
    return [a % 3 if i and a >= 3 and a // 3 == keys[i - 1] // 3 else a for i, a in enumerate(keys)]


def dash_starts(states):
    result = []
    for i in range(1, len(states)):
        a, b = states[i - 1], states[i]
        if b["actionType"] == "Dash" and (
            a["actionType"] != "Dash"
            or (
                b["motionTime"] is not None
                and a["motionTime"] is not None
                and b["motionTime"] < a["motionTime"]
            )
        ):
            result.append(i)
    return result


@dataclass
class Trace:
    case: dict
    states: list
    issues: list
    file: str
    missing: dict

    @property
    def name(self):
        return self.case["name"]

    @property
    def valid(self):
        return not self.issues

    def coord(self, axis):
        import numpy as np

        a = np.array([x["foot" + axis] for x in self.states])
        return a - a[0]


def audit_trace(case, rows, path):
    first = next(i for i, r in enumerate(rows) if r["kind"] == "frame")
    assert rows[first - 1]["kind"] == "settle"
    states = [r["state"] for r in rows[first - 1 :]]
    assert len(states) == len(case["keys"]) + 1 and rows[0]["case"] == case
    issues = []
    missing = Counter()

    def flag(i, code):
        issues.append([i, code])

    if not states[0]["grounded"] or states[0]["held"] or abs(states[0]["vx"]) > 1e-6:
        flag(0, "not_resting")
    for i, s in enumerate(states):
        if s["blocked"] or s["dialogue"]:
            flag(i, "input_lock")
        if s["wallLeft"] or s["wallRight"] or s["ceiling"]:
            flag(i, "wall")
        if s["taken"] != states[0]["taken"] or s["hp"] != states[0]["hp"]:
            flag(i, "hit")
        if abs(s["dt"] - 1 / 60) > 1e-6 or abs(s["unityDt"] - 1 / 60) > 1e-5:
            flag(i, "slow_motion")
        if s["room"] != states[0]["room"] or s["map"] != "Entry(Clone)" or s["enemyCount"]:
            flag(i, "load_or_enemy")
        if s["skull"] != "Skul" or s["difficulty"] != -1 or any(s["traits"]):
            flag(i, "setup")
        if not s["hasCollider"]:
            flag(i, "no_foot")
        if (
            s["bindFrame"] != s["unityFrame"] - 1
            or s["frame"] != states[0]["frame"] + i
            or s["unityFrame"] != states[0]["unityFrame"] + i
        ):
            flag(i, "frame_gap")
        for k in (
            "motion",
            "motionClip",
            "motionObject",
            "actionType",
            "motionTime",
            "dt",
            "x",
            "y",
            "vx",
            "vy",
            "footX",
            "footY",
            "grounded",
            "facing",
            "pressed",
            "held",
            "released",
            "dashCd",
            "dashReady",
        ):
            v = s.get(k)
            if (
                v is None
                or v == ""
                or (isinstance(v, float) and not math.isfinite(v))
                or (k == "motionTime" and not s["hasMotion"])
                or (k.startswith("dash") and not s["hasDash"])
            ):
                missing[k] += 1
        if i == 0:
            continue
        row = rows[first + i - 1]
        a = case["keys"][i - 1]
        expected = mask(a)
        prev = states[i - 1]["held"]
        if row["action"] != a or row["buttons"] != buttons16(a) or row["requested"] != expected:
            flag(i, "command")
        if (
            s["sampled"] & 51 != 51
            or s["held"] != expected
            or s["pressed"] != (expected & ~prev)
            or s["released"] != (prev & ~expected)
        ):
            flag(i, "binding")
    return Trace(case, states, issues, path.name, dict(missing))


def load(folder, split=None, blind=False):
    plan = (PLAN.with_name("blind.json") if blind else PLAN).read_bytes()
    expected = (
        "8855ce8595808a092fd1ba3aeca81f968a222d123f6b08a019723845c9720704" if blind else PLAN_SHA
    )
    assert hashlib.sha256(plan).hexdigest() == expected
    cases = json.loads(plan)
    m = json.loads((folder / "session.json").read_text())
    if m["schema"] != SCHEMA or not all(
        m.get(k) for k in ("matched", "isolated", "game_exited", "save_unchanged", "bridge_removed")
    ):
        raise RuntimeError("session incomplete or exit checks failed")
    assert len(cases) == len(m["trials"])
    for c, t in zip(cases, m["trials"], strict=True):
        assert t["case"] == c and t["status"] == "complete"
        if split and c["split"] != split:
            continue
        path = folder / t["file"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != t["sha256"]:
            raise ValueError("trace digest mismatch")
        with gzip.open(path, "rt", encoding="utf8") as f:
            rows = [json.loads(line) for line in f]
        yield audit_trace(c, rows, path)
