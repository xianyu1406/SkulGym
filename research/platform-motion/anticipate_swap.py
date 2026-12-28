"""Causal within-episode transfer of an action footprint between ground and flight."""
from __future__ import annotations

from bisect import bisect_right
import collections
import gzip
import json
import math
import statistics

from air_handover import digest

HORIZON = 8
MIN_EXAMPLES = 2
SOURCE_TTL = 60
MODELS = ("stationary", "velocity", "ground", "air", "both")


def margin(x, deck):
    return min(x-deck[0], deck[1]-x)


def visible_pair(e, previous_press, observation):
    """Reject stale, post-command or contradictory observations."""
    if observation is None:
        return None
    t = observation["frame"]
    if (not previous_press < t <= e["t"] or e["t"]-t > SOURCE_TTL or
            observation["room"] != e["group"][0] or observation["skull"] != e["form"] or
            not observation["nextSkull"] or observation.get("sensorError", False)):
        return None
    return observation["nextSkull"]


def propose(e, earlier):
    """No post-command measurements from the current event may enter this function."""
    if e["facing"] not in (-1, 1) or e["half"] <= 0:
        raise ValueError("posture")
    if any(a["t"] + HORIZON >= e["t"] for a in earlier):
        raise ValueError("future example")
    use = dict(ground=[s for s in earlier if s["phase"]=="ground"],
               air=[s for s in earlier if s["phase"]=="air"], both=earlier)
    support = e["deck"]
    x, face = e["x"], e["facing"]
    predictions = dict(stationary=0., velocity=e["vx"]*e["dt"]*HORIZON)
    for role, subset in use.items():
        predictions[role] = (face * statistics.median(a["z"] for a in subset)
                             if len(subset) >= MIN_EXAMPLES else 0.)
    votes = sum(margin(x + face*a["z"], support) < -a["half"] for a in earlier)
    valid = len(earlier) >= MIN_EXAMPLES
    overlapping = margin(x, support) >= -e["half"]
    return dict(n=len(earlier), votes=votes, usable=valid,
                count={k:len(q) for k,q in use.items()}, sources=[a["t"] for a in earlier],
                predictions=predictions, initial=overlapping, side=e["side"],
                warn=bool(valid and overlapping and e["side"] and 3*votes >= 2*len(earlier)))


def learn(e):
    point = e["observed"].get(str(HORIZON))
    if (not e["confirmed"] or point is None or e["facing"] not in (-1, 1) or
            not e["following"] or point["half"] <= 0):
        return None
    return dict(t=e["t"], phase=e["phase"], z=point["dx"]*e["facing"], half=point["half"])


def audit(events, views):
    ticks = [v["frame"] for v in views]
    if any(a >= b for a,b in zip(ticks,ticks[1:])):
        raise ValueError("state order")
    history = collections.defaultdict(list)
    first = -1
    result = []
    for e in events:
        if e["t"] <= first:
            raise ValueError("action order")
        if e["phase"] in ("air", "ground"):
            if e["phase"] == "air" and e["valid_edge"]:
                i = bisect_right(ticks, e["t"])-1
                v = views[i] if i >= 0 else None
                incoming = visible_pair(e, first, v)
                entries = [q for q in history.get(incoming, ()) if q["t"]+HORIZON < e["t"]]
                info = {k:e[k] for k in ("t", "deck", "half", "vx", "x", "facing", "dt", "side")}
                row = propose(info, entries)
                row.update(t=e["t"], intended=incoming, state_tick=v["frame"] if incoming else None,
                           phase=e["phase"], form=e["form"])
                after = e["observed"].get(str(HORIZON))
                row.update(confirmed=e["confirmed"], observed=e["following"], first_loss=e["first_loss"],
                           outcome=e["outcome"], valid=bool(after), switched_at=e["changed_at"])
                if after:
                    dx = after["dx"]
                    outside = margin(e["x"]+dx, e["deck"]) < -after["half"]
                    row.update(actual=dx, outside=outside, hurt=after["hurt"],
                               errors={k:abs(dx-p) for k,p in row["predictions"].items()})
                result.append(row)
            q = learn(e)
            if q is not None:
                history[e["following"]].append(q)
        # Even unseen requests invalidate a stale role observation.
        first = e["t"]
    return result


def trace(folder, report):
    p = folder / "states.jsonl.gz"
    with gzip.open(p, "rb") as f:
        fields = ("frame", "room", "skull", "nextSkull", "sensorError")
        views = [{k:r[k] for k in fields} for r in map(json.loads, f)]
    return dict(states=digest(p), rows=audit(report["events"], views))


def aggregate(trials):
    raw = [q for t in trials.values() for q in t["rows"]]
    valid = [q for q in raw if q["valid"]]
    relevant = [q for q in valid if q["initial"] and q["side"]]
    primary = [q for q in relevant if q["usable"]]
    risks = [q for q in primary if q["warn"]]

    def scores(arr):
        return dict(n=len(arr), used={k:sum(r["count"][k]>=MIN_EXAMPLES for r in arr)
                    for k in ("air","ground","both")},
                    error={k:statistics.fmean(r["errors"][k] for r in arr) if arr else None for k in MODELS})

    confusion = {k:0 for k in ("tp", "fp", "tn", "fn")}
    for q in primary:
        confusion[("t" if q["warn"]==q["outside"] else "f")+("p" if q["warn"] else "n")] += 1
    flagged = [name for name,t in trials.items() if any(x["warn"] and x["valid"] for x in t["rows"])]
    known = [q for q in raw if q["intended"]]
    truth = [q for q in known if q["confirmed"]]
    spec = scores(primary)
    ok = (len(flagged)>=4 and len(risks)>=6 and 3*confusion["fp"]<=len(risks) and
          spec["error"]["both"] < min(spec["error"]["stationary"],spec["error"]["air"]))
    return dict(episodes=len(trials), active=len(raw), valid=len(valid), covered=len(known),
                known_resolved=len(truth), intended_mismatch=sum(q["intended"] != q["observed"] for q in truth),
                initial=len(relevant), primary=spec, all_overlapping=scores(relevant),
                unhurt=scores([v for v in primary if not v["hurt"]]),
                flagged_episodes=flagged, events=len(risks), confusion=confusion,
                lost_all=sum(x["outside"] for x in relevant),
                lost_uncovered=sum(x["outside"] for x in relevant if not x["usable"]),
                unknown_after_warning=sum(x["warn"] and not x["valid"] for x in raw),
                warning_contact=dict(collections.Counter(v["outcome"]for v in risks)),
                later_harm=sum(v["first_loss"] is not None and v["first_loss"]>HORIZON for v in risks),
                current_harm=sum(v["hurt"] > 0 for v in risks), screen=ok)
