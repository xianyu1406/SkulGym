"""Compare runs at the same slot without treating independent names as stable IDs."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import base64
import gzip
import hashlib
import json
import math

import numpy as np

COLUMNS = ("tick unity fixed room requested held pressed released sampled bind unityAfter fixedAfter roomAfter "
           "x y footX footY hp maxHp shield damage taken kills bosses gold bones enemyCount cleared blocked dialogue interacting "
           "hasDash invulnerable dashCd risk9 expectedStrike skull second map time scale fixedDt step_dt globalDt reading planning "
           "journal before end work heap predictions0 predictions1 harm3 harm21 exposed9 legacyRisk impactOffset forecastActor "
           "guardResponses policyAction why hasInvulnerability").split()
BUTTONS = "requested held pressed released sampled".split()
UPDATES = "physics delta_unity relative_bind".split()
BASIC = ("room roomAfter x y footX footY hp maxHp shield damage taken kills bosses gold bones enemyCount cleared "
         "blocked dialogue interacting hasDash invulnerable dashCd scale fixedDt step_dt globalDt hasInvulnerability").split()
STRINGS = ("map", "skull", "second")
FEES = ("gap", "reading", "planning", "journal", "issue_to_end", "boundary_wait")


def need(flag, why):
    if not flag:
        raise ValueError(why)


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def decode(path):
    names = {0: ""}
    for row in path.read_text("utf-8-sig").splitlines():
        k, s = row.split("\t")
        key = int(k)
        need(1 <= key <= 16384 and key not in names, "name dictionary")
        names[key] = base64.b64decode(s, validate=True).decode("utf8")
    return names


def encode(ids, names, common):
    seen = np.unique(ids)
    mapping = np.zeros(max(names) + 1, dtype=np.int32)
    for i in seen:
        need(i == int(i) and i in names, "local id")
        word = names[i]
        mapping[int(i)] = common.setdefault(word, len(common))
    return mapping[ids.astype(np.int32)]


def phases(room, division=(60, 300, 900)):
    index = np.arange(len(room))
    first = np.r_[True, room[1:] != room[:-1]]
    age = index - np.maximum.accumulate(index * first)
    return np.searchsorted(division, age, side="right"), np.cumsum(first)


def chapter_ids(path, a, common, segment):
    by_room = defaultdict(set)
    totals = Counter()
    last = -1
    with gzip.open(path, "rb") as src:
        for line in src:
            item = json.loads(line)
            t = int(item["frame"])
            need(t > last, "state sample order")
            last = t
            if t == len(segment):
                totals["post"] += 1
                continue
            need(0 <= t < len(segment) and a["room"][t] == item["room"], "state sample")
            by_room[int(segment[t])].add(item.get("chapter", ""))
            totals["checked"] += 1
            for field, key in (("skull", "skull"), ("map", "map"), ("second", "nextSkull")):
                if key not in item:
                    totals[field + "_absent"] += 1
                    continue
                v = item[key] or ""
                totals[field + "_different"] += int(a[field][t] != common.get(v, -1))
    selected = np.zeros(int(segment[-1]) + 1, dtype=np.int32)
    for k, words in by_room.items():
        if len(words) == 1 and (v := next(iter(words))):
            selected[k] = common.setdefault(v, len(common))
    return selected[segment], dict(totals, segments=int(segment[-1]), known=int(np.count_nonzero(selected)))


def clock(matrix, hz):
    need(hz > 0 and matrix["before"][0] == 0, "clock origin")
    a = matrix
    us = 1.e6 / hz
    need(np.array_equal(a["end"] - a["before"], a["work"]), "timer work")
    prev = np.r_[0., a["end"][:-1]]
    costs = dict(gap=(a["end"] - prev) * us)
    costs.update({k:a[k] * us for k in ("reading", "planning", "journal")})
    costs.update(issue_to_end=(a["work"] - a["reading"] - a["planning"] - a["journal"]) * us,
                 boundary_wait=(a["before"] - prev) * us)
    need(all(np.all(v >= 0) for v in costs.values()) and
         np.allclose(costs["gap"], sum(costs[k] for k in FEES[1:]), atol=1e-6, rtol=1e-10), "timer balance")
    return costs


def avg(costs, n=None):
    length = len(costs["gap"]) if n is None else n
    need(0 <= length <= len(costs["gap"]), "requested length")
    if not length:
        return {"n": 0}
    return dict(n=length, **{k:float(costs[k][:length].mean()) for k in FEES},
                p95=float(np.percentile(costs["gap"][:length],95)),
                p99=float(np.percentile(costs["gap"][:length],99)))


def compare_prefix(a, b):
    need(len(a["held"]) == len(b["held"]) and len(a["held"]), "pair size")
    n = len(a["held"])
    first = {}
    for k in (*BUTTONS, *UPDATES, *BASIC, *STRINGS, "chapter"):
        hit = a[k] != b[k]
        first[k] = int(np.argmax(hit)) if hit.any() else n
    result = {}
    active = []
    for label, keys in (("buttons", BUTTONS), ("fixed", UPDATES), ("game", BASIC),
                        ("names", STRINGS), ("chapter", ["chapter"])):
        active.extend(keys)
        stop = min(first[k] for k in active)
        result[label] = dict(n=stop, earliest=[k for k in active if first[k] == stop and stop < n])
    unknown = (a["chapter"] == 0) | (b["chapter"] == 0)
    bound = min(result["chapter"]["n"], int(np.argmax(unknown)) if unknown.any() else n)
    result["with_known_chapter"] = dict(n=bound)
    return result, first


def aggregate(columns, costs):
    fields = np.stack(columns, axis=1).astype(np.int32)
    categories, inverse = np.unique(fields, axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    values = np.stack([np.bincount(inverse)] + [np.bincount(inverse, weights=costs[k]) for k in FEES], axis=1)
    need(sum(values[:,0]) == len(fields), "mass")
    return {tuple(int(j) for j in k): v for k,v in zip(categories, values, strict=True)}


def groups(a, costs):
    locked = (a["blocked"] > 0) | (a["scale"] <= 0)
    busy = (a["dialogue"] > 0) | (a["interacting"] != 0)
    chapter = a["chapter"]
    wide = [chapter, locked, busy, a["enemyCount"] > 0, np.clip(a["physics"], 0, 2)]
    tight = [chapter, a["map"], a["skull"], locked, busy, a["enemyCount"], a["physics"]]
    return {"wide":aggregate(wide, costs), "context":aggregate(tight, costs),
            "stage":aggregate(tight+[a["phase"]], costs)}


def contrast(before, after, level):
    def count(a):
        return int(sum(v[0] for v in a.values()))
    n, m = count(before), count(after)
    need(n > 0 and m > 0, "empty observations")
    size = 3 if level != "wide" else 1
    def known(k):
        return all(k[i] != 0 for i in range(size))
    keys = sorted(k for k in before.keys() & after.keys() if known(k))
    weights = {k:min(before[k][0] / n, after[k][0] / m) for k in keys}
    common = float(math.fsum(weights.values()))
    need(0 <= common <= 1 + 1e-10, "overlap")
    def coverage(a):
        return dict(n=count(a), missing=int(sum(v[0] for k,v in a.items() if not known(k))),
                    exclusive=int(sum(v[0] for k,v in a.items() if known(k) and k not in weights)))
    def mean(a):
        if not common:
            return {}
        return {name:math.fsum(weights[k] * a[k][i+1] / a[k][0] for k in keys) / common
                for i,name in enumerate(FEES)}
    l,r = mean(before),mean(after)
    changes = {k:r[k]-l[k] for k in l}
    if common:
        need(abs(changes["gap"] - sum(changes[k] for k in FEES[1:])) < 1e-6, "unbalanced difference")
    return dict(mass=common, bins=len(keys), before=coverage(before), after=coverage(after),
                left=l, right=r, delta=changes)


def lane(path, ref, common, length):
    need(ref["n"] == length and ref["not_confirmed"] == 0, "completed original controls")
    hashes = {name:sha(path / name) for name in ("actor.f64", "actions.bin", "actor.labels", "states.jsonl.gz",
              "actor.columns", "actor.stop", "e000/entry.json", "e000/latest.json", "actor-config.json")}
    for k, tag in (("actor.f64","meter"), ("actions.bin","actions"), ("states.jsonl.gz","readings")):
        need(hashes[k] == ref[tag], "measurement changed")
    bits, hz, threads = (path / "actor.columns").read_text("utf-8-sig").splitlines()
    need(bits.split() == COLUMNS and int(threads) > 0 and len(COLUMNS) == 63, "receipt schema")
    source = np.memmap(path / "actor.f64", mode="r", dtype="<f8").reshape(length, len(COLUMNS))
    need(np.isfinite(source).all(), "nonfinite receipt")
    a = {n:source[:,i] for i,n in enumerate(COLUMNS)}
    need(np.array_equal(a["tick"], np.arange(length)), "tick stream")
    need(np.array_equal(a["held"], a["requested"]) and
         np.array_equal(a["held"], np.fromfile(path / "actions.bin", dtype="<i4")), "actual controls")
    need(np.all(np.diff(a["unity"]) == 1) and np.all(a["unityAfter"] == a["unity"] + 1), "engine frames")
    a["physics"] = a["fixedAfter"] - a["fixed"]
    a["relative_bind"] = a["bind"] - a["unity"]
    a["delta_unity"] = a["unityAfter"] - a["unity"][0]
    need(np.all(a["physics"] >= 0) and np.sum(a["physics"]) == ref["steps"], "physics updates")
    names = decode(path / "actor.labels")
    for k in STRINGS:
        a[k] = encode(a[k], names, common)
    a["phase"], segment = phases(a["room"])
    a["chapter"], meta = chapter_ids(path / "states.jsonl.gz", a, common, segment)
    costs = clock(a, int(hz))
    amounts = avg(costs)
    for k in ("gap","p95","p99"):
        need(math.isclose(amounts[k], ref["mean" if k=="gap" else k], abs_tol=.01, rel_tol=1e-6), "timing checks")
    for k in ("reading", "planning", "journal"):
        need(math.isclose(amounts[k], ref["monitor"][k], abs_tol=.01, rel_tol=1e-6), "work checks")
    state = json.loads((path / "e000/entry.json").read_bytes())
    initial = {k:state.get(k) for k in ("seed", "difficulty", "chapter", "map", "room", "hp", "maxHp", "gold",
               "bones", "traits", "items", "skull", "nextSkull", "tech", "variant")}
    return dict(key=ref["slot"], fields=a, cost=costs, receipt=dict(slot=ref["slot"], files=hashes, workers=int(threads),
                initial=initial, early=meta, initial_known=[k for k in initial if k in state],
                totals=amounts, initial_time=float(a["time"][0]), initial_unity=int(a["unity"][0]),
                initial_physics=int(a["fixed"][0])))


def compare(a,b):
    left, right = a["fields"], b["fields"]
    n = len(left["held"])
    prefixes, initial = compare_prefix(left, right)
    left0, right0 = a["receipt"]["initial"], b["receipt"]["initial"]
    changes = [k for k in left0 if left0[k] != right0[k]]
    ends = {v["n"] for v in prefixes.values()} | {60,600,3600,18000,n}
    metrics = {str(k):dict(left=avg(a["cost"],k),right=avg(b["cost"],k)) for k in sorted(ends) if k <= n}
    return dict(n=n, slot=a["key"], fields=initial, changed_initial=changes, scopes=prefixes, durations=metrics)


def combine_pairs(pairs):
    levels = {}
    for key in pairs[0]["scopes"]:
        lengths = [r["scopes"][key]["n"] for r in pairs]
        summary = {}
        if sum(lengths):
            for side in ("left", "right"):
                summary[side] = {name:math.fsum(r["durations"][str(l)][side][name] * l
                             for r,l in zip(pairs, lengths, strict=True) if l) / sum(lengths) for name in FEES}
            summary["change"] = {k: summary["right"][k] - summary["left"][k] for k in FEES}
        levels[key] = dict(shared=sum(lengths), slots=lengths, **summary)
    return levels


def validate_lanes(receipts, stamps):
    for r in receipts:
        h = r["early"]
        need(h["checked"] > 0 and all(h.get(k + "_different", 0) == 0 and h.get(k + "_absent", 0) == 0
               for k in STRINGS), "unaligned text labels")
        need(r["slot"] in stamps and r["files"] == stamps[r["slot"]], "file receipts changed")
