"""Recheck private-commit excursions across the samples of real isolated clients.

High-water growth and the instantaneous step are different statistics.
Do not infer allocation ownership from the thread which recorded a sample.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

MIB = 1 << 20
PHASES = ("between", "sense", "plan", "journal", "frame")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pulse(t, actor, frequency):
    """Describe the largest new high and every >=32 MiB private step."""
    n = len(actor["map"])
    if frequency <= 0 or n == 0 or len(t) != 5*n:
        raise ValueError("clock or shape")
    if not (np.array_equal(t["tick"], np.arange(len(t)) // 5)
            and np.array_equal(t["part"], np.arange(len(t)) % 5)):
        raise ValueError("order")
    high = t["high"].astype(np.int64)
    private = t["private"].astype(np.int64)
    wall = t["wall"].astype(np.int64)
    if (np.any(private <= 0) or np.any(high < private)
            or np.any(np.diff(high) < 0) or np.any(np.diff(wall) < 0)):
        raise ValueError("counters")
    increase = np.diff(high, prepend=high[0])
    net = np.diff(private, prepend=private[0])
    p = int(np.argmax(increase))

    def mark(j):
        tick = int(t["tick"][j])
        return dict(index=int(j), tick=tick, part=PHASES[int(t["part"][j])],
                    current=int(private[j]), high=int(high[j]),
                    rise=int(increase[j]), change=int(net[j]),
                    dt_ms=(int(wall[j])-int(wall[j-1]))*1000/frequency,
                    room=int(actor["room"][tick]), no_map=bool(actor["map"][tick] == 0))

    record = dict(samples=len(t), observed_controls=n, new=int(high[-1])-int(high[0]),
                  extremes=[mark(j) for j in np.flatnonzero(abs(net) >= 32*MIB)],
                  crest=None)
    if p == 0:
        return record
    # Missing at the end of the interval does not imply persistence for even
    # one entire sample period. Keep index p eligible for the first return.
    rem = private[p:] - high[p-1]
    first = np.flatnonzero(2*rem <= increase[p])
    under = None
    if len(first):
        j = p + int(first[0])
        under = dict(**mark(j), controls=int(t["tick"][j])-int(t["tick"][p]),
                     elapsed_ms=(int(wall[j])-int(wall[p]))*1000/frequency)
    k = int(t["tick"][p])
    delta = np.flatnonzero((actor["map"][:-1] != actor["map"][1:]) |
                           (actor["room"][:-1] != actor["room"][1:]))
    before = delta[delta < k]
    after = delta[delta >= k]

    def edge(x):
        # The observed boundary lies between controls x and x+1.
        j = int(x)
        return dict(left=j, right=j+1, offset_left=j-k,
                    left_ms=(int(wall[j*5])-int(wall[p]))*1000/frequency,
                    right_ms=(int(wall[j*5+5])-int(wall[p]))*1000/frequency)

    record["crest"] = dict(**mark(p), prior_high=int(high[p-1]),
                           prior_current=int(private[p-1]),
                           half_or_below=under, end_relative=int(rem[-1]),
                           previous_switch=edge(before[-1]) if len(before) else None,
                           next_switch=edge(after[0]) if len(after) else None,
                           below_previous=bool(np.any(rem < 0)))
    return record


def study(root, tag):
    from peak_phase import parse, stat
    from actor_review import load_actor
    from exception_headings import expanded

    if not tag.isascii() or not tag.replace("_", "").isalnum():
        raise ValueError("study name")
    doc = root / "核验" / (tag+"_peaks.json")
    spec = root / "work" / (tag+".json")
    manifest, plan = read(doc), read(spec)
    if not (manifest["technical"] and manifest["source"] == digest(spec)
            and manifest["program"] == plan["program"] and plan["role"] == "peaks"):
        raise ValueError("verification")
    rows = []
    cost = dict(controls=0, cpu=0., inclusive=0.)
    book = root / "work" / (tag+"-receipts")
    for entry, job in zip(manifest["rows"], plan["allocation"], strict=True):
        name = entry["label"]
        if name != job["label"] or not name.startswith(tag+"_") or not name[len(tag)+1:].isdigit():
            raise ValueError("trial ID")
        f = root / "实验" / name / "slot01"
        measurement = entry["measurement"]
        ref = book / (name+".verified.json")
        data = read(ref)
        if digest(ref) != measurement["evidence"] or not data["accepted"] or not measurement["passed"]:
            raise ValueError("trajectory evidence")
        bound = {k: digest(f/k) for k in data["measurement"]}
        if bound != data["measurement"]:
            raise ValueError("trajectory checksum")
        log = f / "player.log"
        issues = expanded(log.read_text("utf-8", errors="replace").splitlines())
        bound[log.name] = digest(log)
        actor = load_actor(f)
        moves, frequency = actor[:2]
        n = len(moves["tick"])
        if n != measurement["frames"] or n != data["actual"] or n>job["frames"]:
            raise ValueError("length")
        cost["controls"] += n
        cost["cpu"] += measurement["cpu"]
        cost["inclusive"] += measurement["inclusive"]
        path = f / "peak-intervals.bin"
        result = None
        if entry["data"]["active"]:
            bound[path.name] = digest(path)
            if bound[path.name] != entry["data"]["counters"]:
                raise ValueError("counter checksum")
            _, t = parse(path.read_bytes(), n, frequency)
            if stat(t, actor, frequency) != entry["data"]["body"]:
                raise ValueError("interval replay")
            result = pulse(t, moves, frequency)
            if result["new"]/MIB != entry["data"]["body"]["increment"]:
                raise ValueError("high accounting")
        elif path.exists():
            raise ValueError("unexpected recording")
        rows.append(dict(label=name, files=bound, frames=n, log_issues=issues,
                         bound_measurement=digest(ref), excursion=result))
    denials = {}
    for f in sorted(book.glob(tag+"_*.held-*.json")):
        denial = read(f)
        if denial["permitted"] or denial["study"] != digest(spec):
            raise ValueError("preflight")
        denials[f.name] = dict(sha=digest(f), index=denial["index"],
            rejected=[dict(limit_reasons=sorted({s for v in t["limits"] for s in v["causes"]}),
                spread=max(p["available"] for p in t["values"])-min(p["available"] for p in t["values"]),
                max_cpu=max(p["cpu"] for p in t["values"])) for t in denial["windows"] if not t["valid"]])
    return dict(schema="private-excursions/v1", tag=tag, source=digest(doc), spec=digest(spec),
                code=digest(Path(__file__)), cost=cost, denials=denials, rows=rows,
                scope="Post hoc, largest measured high step in each process, in bytes. No attribution to a thread, system or allocation.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("tag")
    parser.add_argument("out", type=Path)
    options = parser.parse_args()
    results = study(options.root, options.tag)
    if options.out.exists():
        if read(options.out) != results:
            raise ValueError("previous report mismatch")
    else:
        with options.out.open("x", encoding="utf8") as out:
            json.dump(results, out, indent=1, ensure_ascii=False, sort_keys=True, allow_nan=False)
    print("Verified", options.tag, results["cost"], len(results["denials"]))
