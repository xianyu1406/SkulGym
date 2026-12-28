"""Measure action-conditioned displacements without assuming that an issued swap happened."""
from __future__ import annotations

import collections
import csv
import hashlib
import math
import statistics
import struct

FULL = 262143
SWAP = 512


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_table(path):
    with path.open(encoding="utf-8-sig") as src:
        rd = csv.DictReader(src, delimiter="\t")
        # Early telemetry had two different Boolean fields both named "left".
        # Match the full known schema before assigning disjoint, unused names.
        if rd.fieldnames and hashlib.sha256("\t".join(rd.fieldnames).encode()).hexdigest() == (
                "7479681f7a4fb29f8b878c05d0e705e16016086740e37cb87b14d995f19b34b0"):
            rd.fieldnames[10] = "left_contact_legacy"
            rd.fieldnames[72] = "left_ground_legacy"
        if not rd.fieldnames or len(rd.fieldnames) != len(set(rd.fieldnames)):
            raise ValueError("ambiguous table")
        for row in rd:
            if None in row or None in row.values():
                raise ValueError("truncated record")
            yield row


def number(row, key):
    v = float(row[key])
    if not math.isfinite(v):
        raise ValueError("invalid measurement " + key)
    return v


def usable(r):
    return r["actorReady"] == "1" and r["inputLock"] == "0" and bool(r["head"])


def decks(folder):
    out = {}
    for r in read_table(folder / "graph.tsv"):
        if r["kind"] != "ground":
            continue
        k = int(r["room"]), int(r["version"]), int(r["id"])
        l, u, y = [number(r, v) for v in ("left", "right", "y")]
        if k in out or l > u:
            raise ValueError("invalid deck")
        out[k] = (l, u, y)
    return out


def read_controls(tape, live, horizon):
    events = {i for i, v in enumerate(tape) if v & SWAP and (not i or not tape[i-1] & SWAP)}
    wanted = {i + j for i in events for j in range(horizon + 1)}
    frames = {}
    last = -1
    for row in live:
        i = int(row["tick"])
        if not last < i < len(tape) or int(row["mask"]) != tape[i]:
            raise ValueError("command alignment")
        last = i
        if i in wanted:
            frames[i] = row
    return sorted(events), frames


def follow(i, frames, tape, geometry, horizon=120):
    r = frames.get(i)
    base = dict(t=i, mask=tape[i])
    if r is None or not usable(r):
        return dict(**base, phase="unobserved" if r is None else "unavailable")
    current = int(r["room"]), int(r["version"])
    a, b = int(r["source"]), int(r["target"])
    old = geometry.get((*current, a))
    deck = geometry.get((*current, b))
    active = (old is not None and deck is not None and a != b and 0 <= int(r["age"]) < horizon)
    dx = (tape[i] & 3)
    side = -1 if dx == 1 else 1 if dx == 2 else 0
    x, y = number(r, "x"), number(r, "y")
    hp, kills = number(r, "damageTaken"), int(r["kills"])
    start = dict(**base, phase="ground" if r["ground"] == "1" else "air", source=a, target=b,
                 group=list(current), valid_edge=active, movement=int(r["movement"]), edge_age=int(r["age"]),
                 form=r["head"], side=side, facing=int(r["facing"]), x=x, y=y, vx=number(r, "vx"),
                 vy=number(r, "vy"), half=number(r, "width"), dt=number(r, "dt"), from_action=r["action"],
                 active_goal=int(r["to"]) if r["requested"] == "1" else None)
    if active:
        left, right, surface = deck
        start.update(deck=list(deck), initial_margin=min(x-left, right-x), delta_y=y-surface,
                     rise=surface-old[2], width=right-left)
    observed = {}
    age = 0
    to_head = change = hurt = touchdown = touched = hit_top = None
    stop = "limit"
    for j in range(1, horizon + 1):
        z = frames.get(i+j)
        if z is None:
            stop = "budget" if i+j >= len(tape) else "gap"
            break
        if (int(z["room"]), int(z["version"])) != current:
            stop = "scene"
            break
        if not usable(z):
            stop = "unavailable"
            break
        if int(z["sampled"]) != FULL or int(z["held"]) != tape[i+j-1]:
            stop = "not_read_back"
            break
        if not change and z["head"] != r["head"]:
            change, to_head = j, z["head"]
        elif change and z["head"] != to_head:
            stop = "second_swap"
            break
        if j > 1 and tape[i+j-1] & SWAP and not tape[i+j-2] & SWAP:
            stop = "second_request"
            break
        if z["ceiling"] == "1" and hit_top is None:
            hit_top = j
        age = j
        damage = number(z, "damageTaken") - hp
        if damage < 0 or int(z["kills"]) < kills:
            raise ValueError("counter reset")
        if damage > 0 and hurt is None:
            hurt = j
        grounded = z["ground"] == "1"
        if j in (1, 4, 8):
            xx = number(z, "x")
            observed[str(j)] = dict(dx=xx-x, dy=number(z, "y")-y, command_dx=(xx-x)*side,
                   hurt=damage, kills=int(z["kills"])-kills, state=z["action"], half=number(z,"width"),
                   margin=min(xx-deck[0], deck[1]-xx) if active else None, grounded=grounded)
        if grounded and touchdown is None:
            touchdown = j
            touched = int(z["from"])
        if touchdown is not None and j >= 8:
            stop = "observed"
            break
    if not active:
        landing = "no_edge"
    elif touchdown is None or touched < 0:
        landing = "unknown"
    else:
        landing = "target" if touched == b else "return" if touched == a else "other"
    confirmed = bool(change and change <= 3)
    return dict(**start, observed=observed, through=age, stop=stop, changed_at=change, following=to_head,
                confirmed=confirmed, first_loss=hurt, first_ceiling=hit_top, contact_at=touchdown,
                contact=touched, outcome=landing)


def forecasts(events):
    """Strictly causal, single-episode, source-conditioned forecasts. No transfer of history."""
    samples = collections.defaultdict(list)
    predictions = []
    last = -1
    for event in events:
        if event["t"] <= last:
            raise ValueError("order")
        last = event["t"]
        if event["phase"] != "air" or not event["side"]:
            continue
        for h in (4, 8):
            key = (event["form"], h)
            # Only the current head is known in this trace before the command.
            # The incoming head is not a legal input for this retrospective estimate.
            earlier = [(t, v) for t, v in samples[key] if t+h < last]
            velocity = event["vx"] * event["dt"] * event["side"] * h
            forecast = statistics.median(v for _, v in earlier) if earlier else None
            now = event["observed"].get(str(h))
            if now is None:
                continue
            value = now["command_dx"]
            row = dict(t=event["t"], h=h, x=value, velocity=velocity, history=forecast,
                       n=len(earlier), sources=[t for t,_ in earlier], confirmed=event["confirmed"],
                       hurt=now["hurt"], active=event["valid_edge"], outcome=event["outcome"],
                       landed=bool(event["contact_at"] is not None and event["contact_at"] <= h))
            predictions.append(row)
            if event["confirmed"]:
                samples[key].append((last, value))
    return predictions


def audit(folder, horizon=120):
    if horizon < 8:
        raise ValueError("short horizon")
    raw = (folder / "actions.bin").read_bytes()
    tape = [x[0] for x in struct.iter_unpack("<I", raw)]
    ticks, frames = read_controls(tape, read_table(folder / "steering.tsv"), horizon)
    geometry = decks(folder)
    events = [follow(t, frames, tape, geometry, horizon) for t in ticks]
    return dict(files={s:digest(folder / s) for s in ("steering.tsv", "actions.bin", "graph.tsv")},
                controls=len(tape), total=len(ticks), counts=dict(collections.Counter(e["phase"] for e in events)),
                events=events, predictions=forecasts(events))
