"""Independently account for nested outgoing health receipts.

Game callbacks can run another effect before the first callback returns. The
same fall 912 -> 892 must not count on both the inner and outer calls. Separate
targets maintain independent stacks. A target debit is assigned once, at its
first observation, and confirmed only by its own positive damage callback.
Original counts, raw outcomes and health are never modified.
"""

import csv, sys, argparse, hashlib, json, gzip, io, math
from collections import defaultdict, Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, digest


def adjusted(pre, now):
    active = defaultdict(list)
    hp = {}
    issues = []
    result = []
    deaths = set()
    for i, e in enumerate(now["events"]):
        kind = e["kind"]
        if kind == "death" and e["dead"]:
            deaths.add(e["src"])
        if kind not in ("health", "prehp"):
            continue
        uid = e["dst"]
        if uid == pre["playerId"]:
            continue
        chain = active[uid]
        key = e["src"], e["move"], e["shot"]
        level = e["hp"]
        if level is None:
            continue
        old = hp.get(uid, level)
        if chain and old > level:
            chain[-1]["loss"] += old - level
            chain[-1]["after"] = level
        hp[uid] = level
        if kind == "prehp":
            chain.append(dict(key=key, loss=0.0, after=level, at=i))
            continue
        if not chain or chain[-1]["key"] != key:
            if key[0] == pre["playerId"]:
                issues.append((uid, i, "unmatched"))
            # A malformed stack cannot prove player attribution.
            chain.clear()
            continue
        hit = chain.pop()
        if key[0] == pre["playerId"] and hit["loss"] > 0 and e.get("amount", 0) > 0:
            result.append((uid, hit["loss"], hit["after"]))
    for uid, chain in active.items():
        if any(h["key"][0] == pre["playerId"] for h in chain):
            issues.append((uid, len(chain), "open"))
    return result, deaths, issues
