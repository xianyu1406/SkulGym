"""Schema checks, entity resolution and real event extraction. No model inputs here."""

import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from keys import wire

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports-v3"
CFG = ROOT / "configs/v3"
PLANS = ROOT / "calibration/v3"
MOVE = {
    1: "AttackA",
    2: "AttackB",
    3: "JumpAttack",
    4: "Skill",
    5: "Skill_Reborn",
    6: "Jump",
    7: "Dash",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(v):
    a = np.array([x for x in v if x is not None and np.isfinite(x)], float)
    if not len(a):
        return dict(n=0, median=None, p95=None, worst=None)
    return dict(
        n=len(a),
        median=float(np.median(a)),
        p95=float(np.percentile(a, 95)),
        worst=float(np.max(a)),
    )


def actors(s):
    for j, key in enumerate(s["enemyIds"]):
        yield dict(
            id=key,
            name=s["enemyNames"][j],
            box=s["enemyBoxes"][4 * j : 4 * j + 4],
            action=s["enemyAction"][j],
            hp=s["enemies"][13 * j + 4],
            facing=s["enemies"][13 * j + 6],
        )


def events(s):
    return s.get("events", [])


def motion(e):
    return e.get("clip") or e["tag"]


@dataclass
class Trial:
    label: str
    file: str
    case: dict
    states: list
    meta: dict

    @property
    def key(self):
        return self.label + "/" + self.file

    @property
    def scene(self):
        return self.case.get("scene", "entry")

    @property
    def group(self):
        return self.case.get("group", "turn")

    @property
    def split(self):
        return self.case.get("split", "probe")

    @property
    def actions(self):
        return self.case["keys"][: len(self.states) - 1]

    @property
    def player(self):
        return self.states[0]["playerId"]

    def emitted(self, kind=None):
        for j, s in enumerate(self.states[1:], 1):
            for e in events(s):
                if (kind is None or kind == e["kind"]) and e["src"] == self.player:
                    yield j, e

    def taken(self, kind="health"):
        for j, s in enumerate(self.states[1:], 1):
            for e in events(s):
                if e["kind"] == kind and e["dst"] == self.player:
                    yield j, e


def load(label, split=None):
    folder = OUT / label
    m = read(folder / "session.json")
    if m["schema"] != "skulgym.trace/3" or not all(
        m[k] for k in ("matched", "save_unchanged", "removed", "game_exited", "isolated")
    ):
        raise ValueError("incomplete or unverified session " + label)
    path = PLANS / (label + ".json")
    assert digest(path) == m["plan_sha"]
    plan = read(path)
    assert len(plan) == len(m["trials"])
    for case, item in zip(plan, m["trials"], strict=True):
        if split and case.get("split") != split:
            continue
        path = folder / item["file"]
        if item["sha256"] != digest(path):
            raise ValueError(str(path))
        with gzip.open(path, "rt", encoding="utf8") as f:
            rows = [json.loads(x) for x in f]
        assert case == rows[0]["case"]
        for j, row in enumerate(rows[1:], 1):
            assert row["a"] == case["keys"][j - 1] and row["request"] == wire(row["a"])
        yield Trial(label, path.name, case, [r["s"] for r in rows], item)
