"""Cross-check a private observation against separate original control and hit receipts.

The contact data are *filtered* hits from Performance.Hit and ThreatTrace.Received.
An incoming callback has no outgoing amount credited. A zero amount or a false
callback is still a row. Only the mark at the original callback gives its tick.
"""
from collections import Counter
from hashlib import sha256
import math
import struct
from air_handover import digest, read_table

HEADER = struct.Struct("<8sq")
DAMAGE = struct.Struct("<iq13i10d2f")
DFIELDS = ("index elapsed tick reading victim owner projectile incoming result attribute attack motion "
           "can_crit critical priority base percent multiplier chance crit_factor crit_percent fixed ignore "
           "raw credit x y").split()
TAIL = struct.Struct("<iiiq")
REQUEST = struct.Struct("<6i6f5i6B")
MOVEMENT = 1 | 2 | 8 | 16 | 32


def need(ok, why):
    if not ok:
        raise ValueError(why)


def damage_rows(path):
    size = path.stat().st_size
    need(HEADER.size + TAIL.size <= size <= HEADER.size + 32768 * DAMAGE.size + TAIL.size, "contact size")
    data = path.read_bytes()
    sig, hz = HEADER.unpack_from(data)
    sentinel, n, omitted, work = TAIL.unpack_from(data, len(data) - TAIL.size)
    need(sig == b"SGDMG001" and sentinel == -1 and hz > 0 and 0 <= n <= 32768 and omitted >= 0 and
         (n == 32768 or omitted == 0) and work >= 0 and len(data) == HEADER.size + n * DAMAGE.size + TAIL.size,
         "contact closure")
    rows = []
    last = 0
    for i, items in enumerate(DAMAGE.iter_unpack(data[HEADER.size:-TAIL.size])):
        row = dict(zip(DFIELDS, items, strict=True))
        need(i == row["index"] and row["elapsed"] >= last and
             all(row[k] in (0, 1) for k in ("incoming", "result", "can_crit", "critical")), "event order")
        last = row["elapsed"]
        rows.append(row)
    return rows, dict(hz=hz, events=n, omitted=omitted, work=work, seconds=work / hz)


def same(x, y):
    return x == y or (math.isnan(x) and math.isnan(y))


def contact_checks(rows, amounts, injuries, n):
    stats = Counter()
    missing = Counter()
    for row in rows:
        need(-1 <= row["tick"] < n, "contact time")
        incoming = row["incoming"]
        stream = "in" if incoming else "out"
        stats[stream] += 1
        if incoming:
            need(stats[stream] <= len(injuries), "unmatched receipt")
            hit = injuries[stats[stream] - 1]
            need(int(hit["number"]) == stats[stream] and row["credit"] == 0 and
                 row["tick"] == int(hit["last"]) and
                 all(int(hit[k]) == row[k] for k in ("reading", "owner", "projectile", "result")) and
                 same(row["raw"], float(hit["amount"])), "incoming receipt")
        else:
            need(stats[stream] <= len(amounts), "unmatched outgoing")
            hit = amounts[stats[stream] - 1]
            need(int(hit["seq"]) == stats[stream] and row["reading"] == -1 and
                 row["tick"] == int(hit["tick"]) and row["victim"] == int(hit["victim"]) and
                 same(row["credit"], float(hit["amount"])) and 0 < row["credit"] <= row["raw"] <= 200000,
                 "outgoing receipt")
            stats["capped"] += int(row["credit"] < row["raw"])
        stats[stream + "_false"] += 1 - row["result"]
        stats[stream + "_zero"] += int(row["raw"] == 0)
        stats[stream + "_critical"] += row["critical"]
        stats[stream + "_shot"] += int(row["projectile"] != 0)
        for field in DFIELDS[-12:]:
            if not math.isfinite(row[field]):
                missing[stream + "_" + field] += 1
    need(len(amounts) == stats["out"] and len(injuries) == stats["in"], "partial coverage")
    return dict(totals=dict(stats), nonfinite=dict(missing))


def ground_rows(path):
    """Check framing, tick identity, bounded size, per-row digest and monotone ordering.

    Do not infer solver correctness here. A second pass must use the original
    runtime and verify the complete world, result and all work counters.
    """
    size = path.stat().st_size
    need(44 <= size <= 4194304, "snapshot bytes")
    buf = path.read_bytes()
    need(buf[:12] == b"SGROUT02\x02\x00\x00\x00", "live origin required")
    end = len(buf) - 32
    stop, attempts, written, omitted, overhead, hz = struct.unpack_from("<4i2q", buf, end)
    need(stop == -1 and 0 <= written <= 256 and omitted >= 0 and attempts == written + omitted and
         overhead >= 0 and hz > 0, "request closure")
    pos = 12
    rows = []
    for i in range(written):
        need(pos + 4 <= end, "row length")
        length, = struct.unpack_from("<i", buf, pos)
        pos += 4
        need(REQUEST.size <= length <= 262144 and pos + length + 32 <= end, "request size")
        digest_bytes = buf[pos + length:pos + length + 32]
        need(sha256(buf[pos:pos + length]).digest() == digest_bytes, "row hash")
        row = REQUEST.unpack_from(buf, pos)
        src, index, t, room, version, goal, gx, x, y = row[:9]
        need(src == 2 and index == i and t >= 0 and (not rows or rows[-1]["tick"] < t) and
             all(map(math.isfinite, row[6:12])) and all(v in (0, 1) for v in row[-6:]), "request identity")
        # Exclude only the sequential index for same-query comparison.
        payload = sha256(buf[pos + 8:pos + length]).hexdigest()
        rows.append(dict(tick=t, room=room, version=version, start=row[13], goal=goal, goalX=gx,
                         x=x, y=y, wall=row[18], hash=payload))
        pos += 32 + length
    need(pos == end, "request truncated")
    return rows, dict(written=written, attempted=attempts, omitted=omitted, seconds=overhead / hz, hz=hz)


def sign(mask):
    return (0, -1, 1, 0)[mask & 3]


def gate(raw, state, last_dash):
    """Re-evaluate only the key restrictions of ContinueRoute, before other control layers."""
    need(raw >= 0 and not raw & ~MOVEMENT and (raw & 3) != 3, "motion bits")
    key = raw
    if key & 32 and (not int(state["dash"]) or int(state["evade"]) or int(state["tick"]) - last_dash <= 15
                     or sign(int(state["held"])) != sign(key)):
        key &= ~32
    if key & 16 and (int(state["held"]) & 16 or int(state["ceiling"]) or
                     (not int(state["ground"]) and int(state["air"]) > 0)):
        key &= ~16
    return key


def verify_visits(cases, attempts, bids, sampled, old, pairs, states, hz):
    need(len(cases) == len(bids) == attempts, "solver coverage")
    need(len(cases) == len({int(r["tick"]) for r in cases}), "ambiguous multiple calls")
    kept = {x["tick"]: x for x in sampled}
    old_kept = {x["tick"]: x for x in old}
    pair_ticks = [int(r["tick"]) for r in pairs]
    need(pair_ticks == list(old_kept) == [int(r["tick"]) for r in cases if int(r["paired"])], "pair accounting")
    measured = Counter()
    for i, (visit, bid) in enumerate(zip(cases, bids, strict=True)):
        t = int(visit["tick"])
        need(t in states, "unknown solve")
        state = states[t]
        need(int(visit["id"]) == i and int(visit["hz"]) == hz and int(visit["copyMatch"]) == 1 and
             int(visit["target"]) == int(bid["effective"]) and int(visit["valid"]) == (int(visit["target"]) >= 0) and
             all(visit[k] == bid[k] == state[k] for k in ("tick", "room", "version")) and
             all(visit[k] == state[k] for k in ("left", "right")) and
             all(int(visit[k]) >= 0 for k in ("clone", "compare")), "solver receipt")
        if t in kept:
            row = kept.pop(t)
            need(all(row[k] == int(bid[k]) for k in ("room", "version", "start", "goal")) and
                 struct.pack("<f", row["goalX"]) == struct.pack("<f", float(bid["goalX"])), "request parameters")
            if t in old_kept:
                need(old_kept[t] == row, "paired stream mismatch")
                measured["paired_same"] += 1
        measured["clone"] += int(visit["clone"])
        measured["compare"] += int(visit["compare"])
        measured["valid"] += int(visit["valid"])
        measured["complete"] += int(visit["complete"])
        measured["down"] += int(visit["op"] == "2")
    need(not kept, "unmatched checkpoint")
    return dict(measured)


def verify_follow(rows, states, tape):
    counts = Counter()
    last = -1
    for raw in rows:
        r = {k: int(v) for k, v in raw.items()}
        tick = r["tick"]
        need(last < tick < len(tape) and tick in states and 0 <= r["age"] < 128, "guidance order")
        last = tick
        state = states[tick]
        key = r["after"]
        need(all(r[k] == int(state[k]) for k in ("room", "version", "held")) and
             key == int(state["proposedMask"]) and gate(r["raw"], state, r["lastDash"]) == key,
             "guidance gate")
        counts["n"] += 1
        counts["changed_by_gate"] += int(r["raw"] != key)
        counts["changed_after_gate"] += int(key != tape[tick] & MOVEMENT)
        counts["raw_down"] += int(r["raw"] & 24 == 24)
        counts["down_gated"] += int(r["raw"] & 24 == 24 and key & 24 != 24)
        counts["onset"] += int(r["age"] == 0)
    return dict(counts)


FILES = ("damage-packets.bin", "impacts.tsv", "hurt-receipts.tsv", "all-ground.bin", "solve-visits.tsv",
         "guide-commands.tsv", "actions.bin", "steering.tsv", "lift-bids.tsv", "solve-inputs.bin", "route_pair.tsv")


def observe(play):
    tape = [x for x, in struct.iter_unpack("<I", (play / "actions.bin").read_bytes())]
    cases = list(read_table(play / "solve-visits.tsv"))
    commands = list(read_table(play / "guide-commands.tsv"))
    phases = {int(x["tick"]) for group in (cases, commands) for x in group}
    states = {}
    for s in read_table(play / "steering.tsv"):
        t = int(s["tick"])
        need(0 <= t < len(tape) and tape[t] == int(s["mask"]), "control identity")
        if t in phases:
            need(t not in states, "duplicate observation")
            states[t] = s
    packets, meta = damage_rows(play / "damage-packets.bin")
    need(not meta["omitted"], "unresolved contact limit")
    credit = contact_checks(packets, list(read_table(play / "impacts.tsv")),
                            list(read_table(play / "hurt-receipts.tsv")), len(tape))
    complete, counts = ground_rows(play / "all-ground.bin")
    subset, sub = ground_rows(play / "solve-inputs.bin")
    need(counts["hz"] == sub["hz"] == meta["hz"] and sub["omitted"] == 0, "matched clock")
    costs = verify_visits(cases, counts["attempted"], list(read_table(play / "lift-bids.tsv")), complete,
                          subset, list(read_table(play / "route_pair.tsv")), states, counts["hz"])
    guided = verify_follow(commands, states, tape)
    return dict(controls=len(tape), contacts=dict(meta, **credit), requests=dict(counts, **costs), legacy=sub,
                guidance=guided, files={p: digest(play / p) for p in FILES})
