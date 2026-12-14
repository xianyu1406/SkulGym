from pathlib import Path
import sys, json, gzip, hashlib, datetime, csv, math
from collections import Counter, defaultdict
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "calibration/v52"))
from common52 import OUT as V52, read, write, now, sha, csvread, csvout, check, verify

OUT = ROOT / "reports-v5.3"
CFG = ROOT / "configs/v5.3"


def stream(path):
    with gzip.open(path, "rt", encoding="utf8") as f:
        for row in f:
            yield json.loads(row)


def group(data, *fields):
    d = defaultdict(list)
    for q in data:
        d[tuple(q[k] for k in fields)].append(q)
    return [(dict(zip(fields, i)), v) for i, v in sorted(d.items())]


def digest(keys):
    return hashlib.sha256(bytes(keys)).hexdigest()


def keepers(s):
    return [u for u, name in zip(s["enemyIds"], s["enemyNames"]) if name == "ForestKeeper"]


def loc(s, u):
    j = s["enemyIds"].index(u)
    a = s["enemies"][13 * j : 13 * (j + 1)]
    return s["x"] + a[0], s["y"] + a[1], a[6], s["enemyMotionClips"][j], a[10]


def strict(s, ids):
    for u in ids[:3]:
        if u not in s["enemyIds"]:
            return False
        x, y, d, clip, p = loc(s, u)
        if clip != "Attack" or not (
            0 < round(105 * p) <= 45 and -0.60 <= (s["x"] - x - 0.067) * d <= 1.70
        ):
            return False
    return True


def hp_events(s, ids, mapping):
    pre = {}
    lethal = set()
    dead = set()
    loss = 0.0
    events = []
    for e in s["events"]:
        a, b = e["src"], e["dst"]
        tag = a, b, e["move"], e["shot"]
        if e["kind"] == "death" and e["dead"] and a in ids:
            dead.add(a)
        if e["kind"] == "prehp":
            pre[tag] = e["hp"]
        if e["kind"] != "health":
            continue
        amount = max(0, pre.pop(tag, e["hp"]) - e["hp"])
        if a == s["playerId"] and b in ids and e["hp"] == 0 and amount > 0 and e["amount"] > 0:
            lethal.add(b)
        if b == s["playerId"]:
            species = mapping.get(a, "unknown")
            cat = (
                "target"
                if a in ids[:3]
                else "extra"
                if a in ids
                else "keeper"
                if species == "ForestKeeper"
                else "unknown"
                if species == "unknown"
                else "other"
            )
            loss += amount
            events.append(
                dict(
                    src=a,
                    move=e["move"],
                    shot=e["shot"],
                    species=species,
                    cause=cat,
                    amount=amount,
                    evading=bool(e["evading"]),
                    immune=bool(e["immune"]),
                )
            )
    return sorted(ids.index(x) for x in lethal & dead), events, loss
