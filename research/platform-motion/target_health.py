"""Audit the last observed health of the actual target, never synthesizing a death.

Records are diagnostic outcomes. Post-state fields and last-observation
flags must not be included in the state that chooses the current action.
"""
from collections import Counter, defaultdict
import math

from contact_terms import finite, values
from observation_packets import damage_rows, need
from threat_stream import stream


def agrees(a, b):
    return math.isclose(a, b, rel_tol=1.e-6, abs_tol=.001)


def target(row, actor):
    if row is None:
        return None
    visible = [v for v in row["enemy"] if v[0] == actor]
    need(len(visible) <= 1, "ambiguous target id")
    if not visible:
        return None
    e = visible[0]
    # Instance id is prepended. Current/max HP are fields 4/5 of the 13-value entity vector.
    need(len(e) == 18 and all(map(math.isfinite, e)) and e[13] in (0, 1), "target projection")
    return dict(t=row["t"], room=row["room"], hp=e[5], maximum=e[6], kind=e[8], protected=bool(e[13]))


def joint_clock(rows, t):
    if not 0 <= t < len(rows) - 1:
        return "edge"
    a,b = rows[t:t+2]
    need(a["t"] == t and b["t"] == t+1, "wrong control")
    if a["room"] != b["room"]:
        return "room"
    if a["player"] != b["player"]:
        return "player"
    if a["sampled"] != 262143 or b["sampled"] != 262143 or b["held"] != a["key"]:
        return "readback"
    return "paired"


def view(rows, t, actor, future=12):
    items = []
    for tick in range(t, min(len(rows), t + future + 1)):
        if tick < 0:
            continue
        if tick > t and joint_clock(rows, tick-1) != "paired":
            break
        items.append(target(rows[tick], actor))
    return items


def group(rows, key, packets, last, next_tick):
    t, actor = key
    status = joint_clock(rows, t)
    pre = target(rows[t], actor) if 0 <= t < len(rows) else None
    post = target(rows[t+1], actor) if 0 <= t+1 < len(rows) else None
    raw = math.fsum(p["raw"] for p in packets)
    credited = math.fsum(p["credit"] for p in packets)
    clean = all(not p["fixed"] and not p["critical"] and finite(p) for p in packets)
    full = sum(math.ceil(values(p)["product"]) for p in packets) if clean else None
    paired = status == "paired" and pre is not None and post is not None
    observed = pre["hp"] - post["hp"] if paired else None
    altered = bool(paired and (pre["kind"] != post["kind"] or not agrees(pre["maximum"],post["maximum"])))
    clipped = min(max(0, pre["hp"]), full) if clean and pre else None
    mismatch = bool(clean and not agrees(raw, full))
    unexplained = bool(clipped is not None and not agrees(raw, clipped))
    gap_after = bool(pre and post is None)
    enough = bool(clean and pre and (pre["hp"] >= full or agrees(pre["hp"],full)))
    accounted = bool(paired and agrees(raw, observed))
    counter = bool(mismatch and enough and paired and not altered and accounted)
    return dict(t=t, victim=actor, n=len(packets), seq=[q["index"] for q in packets], status=status,
                first=pre, following=post, ordinary=clean, has_fixed=any(p["fixed"] != 0 for p in packets),
                has_critical=any(p["critical"] for p in packets), last=last, next_tick=next_tick, callback=raw,
                credited=credited, paired=paired, observed=observed, altered=altered,
                projected=full, capped=clipped, read_match=accounted, mismatch=mismatch, unexplained=unexplained,
                normal_error=abs(full-raw) if clean else None, capped_error=abs(raw-clipped) if clipped is not None else None,
                short=bool(clean and pre and not enough), sufficient=enough, over=bool(pre and raw > pre["hp"] and not agrees(raw,pre["hp"])),
                equal=bool(pre and agrees(raw,pre["hp"])), absent_next=gap_after, counter=counter,
                trail=view(rows,t,actor) if unexplained or (paired and not accounted) else None)


def summarize(sets):
    totals = Counter()
    for x in sets:
        totals["n"] += 1
        totals["packets"] += x["n"]
        totals["multiple"] += x["n"] > 1
        totals["pre"] += x["first"] is not None
        totals["next"] += x["following"] is not None
        totals["clock_broken"] += x["status"] != "paired"
        if x["paired"]:
            totals["increased"] += x["observed"] < -.001
            totals["unchanged"] += agrees(x["observed"],0)
            totals["other"] += not x["read_match"]
        for k in ("ordinary", "has_fixed", "has_critical", "last", "paired", "read_match", "altered",
                  "mismatch", "short", "sufficient", "equal", "over", "absent_next", "unexplained", "counter"):
            totals[k] += x[k]
        if x["ordinary"] and x["first"]:
            totals["base_right"] += not x["mismatch"]
            totals["cap_right"] += not x["unexplained"]
            totals["corrected"] += x["mismatch"] and not x["unexplained"]
            totals["broken"] += not x["mismatch"] and x["unexplained"]
    return dict(counts=dict(totals), callback=math.fsum(x["callback"] for x in sets),
                credited=math.fsum(x["credited"] for x in sets),
                raw_absolute=math.fsum(x["normal_error"] for x in sets if x["capped"] is not None),
                capped_absolute=math.fsum(x["capped_error"] for x in sets if x["capped"] is not None),
                observed_error=math.fsum(abs(x["observed"] - x["callback"]) for x in sets if x["paired"]))


def breakdown(results):
    ordinary = [x for x in results if x["ordinary"]]
    data = dict(all=results, ordinary=ordinary, paired=[x for x in ordinary if x["paired"]],
                repeated=[x for x in ordinary if not x["last"]], final=[x for x in ordinary if x["last"]],
                multiple=[x for x in results if x["n"] > 1], no_post=[x for x in results if x["absent_next"]],
                non_ordinary=[x for x in results if not x["ordinary"]])
    return {key:summarize(group) for key,group in data.items()}


def check(rows, receipts):
    keyed = defaultdict(list)
    count = 0
    for i, p in enumerate(receipts):
        need(p["index"] == i, "callback sequence")
        if p["incoming"]:
            continue
        need(-1 <= p["tick"] < len(rows) and p["raw"] > 0, "invalid positive callback")
        count += 1
        keyed[p["tick"], p["victim"]].append(p)
    later, result = {}, []
    for key in sorted(keyed, reverse=True):
        t, actor = key
        result.append(group(rows,key,keyed[key],actor not in later,later.get(actor)))
        later[actor] = t
    result.reverse()
    need(sum(len(r["seq"]) for r in result) == count, "missing grouped callbacks")
    return result


def measure(play):
    rows = list(stream(play / "threat-inputs.bin", {}))
    packets, header = damage_rows(play / "damage-packets.bin")
    need(not header["omitted"], "incomplete callback tape")
    items = check(rows, packets)
    return dict(records=items, summary=breakdown(items), observed=len(rows))
