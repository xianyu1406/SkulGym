"""Online causal input and independent event accounting for the two exams."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "src/skulgym/duel"))
from signals import WIDTH  # noqa: E402

OUT = ROOT / "reports-v4"
CFG = ROOT / "configs/v4"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def save(p, data):
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf8",
        newline="\n",
    )


def mask_cues(x):
    z = x.copy()
    for off in (0, WIDTH):
        z[off + 11] = 0
        for slot in (12, 24):
            z[off + slot + 6 : off + slot + 10] = 0
    return z


def assess(initial, rows, exam, reason=None):
    """Flags use *settlements*, not just attempted input or lower final HP."""
    hits = []
    warnings = {}
    dash_seen = {}
    casts = []
    contacts = []
    dodges = []
    connected = []
    deaths = []
    interrupts = []
    walk = []
    displaced = []
    other = []
    unknown = []
    dashes = []
    whiffs = 0
    hitloss = 0
    damage = 0.0
    first_damage = None
    attempts = 0
    active0 = []
    for a in initial["actors"]:
        if a["wind"]:
            pair = (a["id"], a["seq"])
            warnings[pair] = 0
            active0.append(pair)
    prev = initial
    for j, r in enumerate(rows, 1):
        if r["dash"]:
            dashes.append(j)
            for a in prev["actors"]:
                pair = (a["id"], a["seq"])
                if a["wind"] and pair in warnings and r["cmd"] in (6, 7, 8):
                    dash_seen[pair] = j
        for a in r["actors"]:
            pair = (a["id"], a["seq"])
            if a["wind"] and pair not in warnings:
                warnings[pair] = j
            if a["cancel"]:
                interrupts.append((j, a["id"]))
        if r["deal"] > 0:
            hits.append(j)
            damage += r["deal"]
        if r["kill"]:
            deaths.append(j)
        hitloss += r["loss"]
        if r["loss"] > 0 and first_damage is None:
            first_damage = j
        whiffs += int(r["cast"] and not r["any_hit"])
        attempts += int(r["cast"])
        for contact in r["contacts"]:
            ident, seq, amount, evaded, immune = contact
            pair = ident, seq
            contacts.append((j, ident, seq, amount))
            if amount > 0:
                continue
            if evaded:
                dodges.append((j, ident))
                if (
                    pair in dash_seen
                    and 0 <= j - dash_seen[pair] < 13
                    and pair in [tuple(x) for x in r["enemy_casts"]]
                    and r["loss"] == 0
                ):
                    connected.append([warnings[pair], dash_seen[pair], j, ident, seq])
            elif immune:
                other.append(j)
            else:
                unknown.append(j)
        for pair in r["enemy_casts"]:
            pair = tuple(pair)
            casts.append((j, *pair))
            if not any(tuple(c[:2]) == pair for c in r["contacts"]):
                if pair in dash_seen:
                    displaced.append(j)
                elif abs(r["x"] - initial["x"]) > 0.01 or any(
                    a["cmd"] in (1, 2) for a in rows[max(0, j - 45) : j]
                ):
                    walk.append(j)
        prev = r
    kill = bool(deaths)
    tech = reason in ("technical", "invalid_binding", "aborted", "unconfirmed")
    clean = bool(kill and hitloss == 0 and not tech)
    after = [
        [*v, next(h for h in hits if h > v[2])] for v in connected if any(h > v[2] for h in hits)
    ]
    chains = [v for v in after if hits and 0 < hits[0] < v[0] < v[1] <= v[2] < v[-1]]
    strict = [v for v in chains if v[3] == initial["actors"][0]["id"]]
    if tech:
        clean = False
    return dict(
        kill=kill and not tech,
        clean=clean,
        damage=damage,
        loss=hitloss,
        exchange=bool(deaths and rows[deaths[0] - 1]["loss"] > 0),
        frames=len(rows),
        kill_frame=deaths[0] if kill else None,
        first_damage=first_damage,
        first_hit=hits[0] if hits else None,
        target_hits=len(hits),
        hits=hits,
        active_at_start=bool(active0),
        opportunities=len(casts),
        attacked=bool(casts),
        attack_times=casts,
        warnings=len(warnings),
        contacts=len(contacts),
        contact_times=contacts,
        evades=len(dodges),
        confirmed=len(connected),
        confirmed_times=connected,
        active_evade=bool(connected),
        counter=bool(after),
        clean_counter=bool(after and clean),
        full=bool(clean and strict),
        chain_any=bool(clean and chains),
        links=after,
        whiffs=whiffs,
        casts=attempts,
        dashes=dashes,
        interrupts=interrupts,
        displaced=displaced,
        walking=walk,
        other_immunity=other,
        unresolved=unknown,
        no_cast_clean=bool(clean and not casts),
        status=reason
        or (
            "clean"
            if clean
            else "damaged_kill"
            if kill
            else "player_dead"
            if rows and rows[-1]["hp"] <= 0
            else "timeout"
        ),
    )


def blank(reason):
    return assess(dict(actors=[], x=0), [], "", reason)


def summarize(rows):
    num = [
        "kill",
        "clean",
        "attacked",
        "active_at_start",
        "opportunities",
        "contacts",
        "evades",
        "confirmed",
        "active_evade",
        "counter",
        "clean_counter",
        "full",
        "chain_any",
        "loss",
        "no_cast_clean",
        "whiffs",
        "casts",
    ]
    out = dict(n=len(rows), **{k: sum(r[k] for r in rows) for k in num})
    out["status"] = dict(Counter(r["status"] for r in rows))
    times = [r["kill_frame"] for r in rows if r["kill"]]
    out["median_kill"] = float(np.median(times)) if times else None
    for k in (
        "walking",
        "displaced",
        "interrupts",
        "other_immunity",
        "unresolved",
        "dashes",
        "exchange",
    ):
        out[k] = sum(bool(r[k]) for r in rows)
    return out
