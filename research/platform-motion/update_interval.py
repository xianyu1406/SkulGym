"""Reconstruct ordered input episodes without counting a re-press as a failed purchase.

Time units for the input tables are the local monotonic counter's ticks.
Only gate_observation consumes information available during the present decision.
Future visibility, hold duration and effects are separate, retrospective labels.
"""
from bisect import bisect_right
from collections import Counter
import gzip
import json
import math
from statistics import median

import numpy as np

USE = 1 << 11
HORIZONS = (1, 6, 30, 120, 360)
MATERIAL = ("items", "slots", "essence", "skull", "nextSkull", "upgrades", "unlocked")
CURRENCY = ("gold", "bones", "quartz", "darkQuartz")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def groups(a, bit=USE):
    """Verify hold starts, separate dropped release events from tape truncation."""
    n = len(a["held"])
    require(n > 0 and bit > 0 and bit & (bit - 1) == 0, "invalid input bit")
    def indicator(key):
        r = a[key]
        require(len(r) == n and np.all(np.equal(r, np.floor(r))) and np.all(r >= 0), "invalid action")
        return (r.astype(np.int64) & bit) != 0
    down = indicator("held")
    earlier = np.r_[False, down[:-1]]
    require(np.array_equal(down, indicator("requested")), "unread request")
    require(np.array_equal(indicator("pressed"), down & ~earlier), "press edges")
    # Some UI transitions suppress released even when the sampled held bit has cleared.
    # Label every missing release downstream. A release with no falling edge is not attributed.
    require(not np.any(indicator("released") & ~(~down & earlier)), "unexpected release")
    require(np.all(indicator("sampled")[down | earlier]), "unobserved action")
    start = np.flatnonzero(down & ~earlier).tolist()
    stop = np.flatnonzero(np.r_[down[:-1] & ~down[1:], down[-1]]).tolist()
    out = list(zip(start, stop))
    require(len(start) == len(stop) and sum(b - t + 1 for t, b in out) == int(down.sum()),
            "incomplete input episodes")
    return out


def stock(q, uid):
    if not uid:
        return None
    ids = q["objectIds"] or []
    indices = [i for i, k in enumerate(ids) if k == uid]
    require(len(indices) <= 1, "duplicated object id")
    if not indices:
        return None
    i = indices[0]
    loc = q["objects"][i * 6:i * 6 + 6]
    require(len(loc) == 6, "object position")
    title = q["objectNames"][i] or ""
    return dict(name=title, kind=title.split("/")[0], goods=(q["stock"][i] or ""),
                ask=q["prices"][i], uid=uid, x=float(q["x"]+loc[0]), y=float(q["y"]+loc[1]),
                available=bool(loc[2] and loc[3]), exit=bool(loc[5]))


def relation(src, obj, tolerance=0.02):
    if obj is None:
        return "absent"
    if src is None:
        return "unknown"
    if any(src[k] != obj[k] for k in ("uid", "name", "goods", "ask", "exit")):
        return "substitution"
    if math.hypot(src["x"]-obj["x"], src["y"]-obj["y"]) > tolerance:
        return "moved"
    return "active" if obj["available"] else "inactive"


def gate_observation(previous, current, hz):
    """Compare three clocks. Do not request any current end or subsequent field."""
    if previous is None:
        return None
    distance = current["t"] - previous["t"]
    require(hz > 0 and distance >= 2 and previous["perceived"] <= previous["end"]
            <= current["before"] <= current["perceived"], "nonsequential time")
    s = current["perceived"] - previous["end"]
    origin = current["before"] - previous["before"]
    age = current["perceived"] - previous["perceived"]
    lower = current["before"] - previous["end"]
    eligible = bool(current["epoch"] == previous["epoch"] and previous["uid"] and previous["duration"] == 1
                    and current["available"])
    # Use integer comparisons at the exact boundary, including non-MHz clocks.
    return dict(steps=distance, same_epoch=current["epoch"] == previous["epoch"],
                earlier_focus=bool(previous["uid"]), earlier_length=previous["duration"],
                same_uid=bool(previous["uid"] == current["uid"] and current["uid"]),
                prior_duration=(previous["end"]-previous["before"])/hz,
                started=origin/hz, after_end=lower/hz, sensed=age/hz, candidate=s/hz,
                original_short=origin*1000 < 209*hz, sensed_short=age*1000 < 209*hz,
                boundary_short=lower*1000 < 209*hz, short_200=s*1000 < 200*hz,
                short_209=s*1000 < 209*hz, earlier_than_15=distance < 15, eligible=eligible)


def load_states(path, a, events, indices):
    result = {}
    with gzip.open(path, "rb") as src:
        prior = -1
        for line in src:
            q = json.loads(line)
            t = q["frame"]
            require(t > prior, "unordered observations")
            prior = t
            if t >= len(indices) or not indices[t]:
                continue
            require(t >= 0 and all(q[k] == a[k][t] for k in ("room", "gold", "bones", "interacting")),
                    "decision and state disagree")
            if t > 0:
                # State is sensed before the current key. Its sampled input is from the previous step.
                require(all(q[k] == a[k][t-1] for k in ("held", "pressed", "released")),
                        "unexpected pre-action snapshot")
            result[t] = q
    require(all(t in result for t, _ in events), "missing action snapshot")
    return result


def progression(q, initial, obj):
    """Detect possible alternatives to treating a second key as proof of failure."""
    flags = [k for k in CURRENCY + MATERIAL if q[k] != initial[k]]
    if obj is not None:
        r = relation(obj, stock(q, obj["uid"]))
        if r != "active":
            flags.append(r)
    return flags


def aftermath(a, snapshots, times, t, end, next_t, until, item, planned):
    stop = min(next_t, until-1)
    require(0 <= t <= stop < len(a["room"]), "interval")
    uid = int(a["interacting"][t])
    horizon = {}
    stored = times[bisect_right(times,t):bisect_right(times,stop)]
    flags = {}
    initial = snapshots[t]
    def moment(name, index):
        if index is not None and name not in flags:
            flags[name] = int(index)
    def find(key, criterion, label):
        v = a[key][t+1:stop+1]
        hit = np.flatnonzero(criterion(v, a[key][t]))
        if hit.size:
            moment(label, hit[0]+1)
    for key in ("gold", "bones", "dialogue", "maxHp", "blocked"):
        find(key, np.not_equal, key)
    for key in ("hp", "shield", "taken"):
        find(key, np.greater, key+"_up")
    find("hp", np.less, "hp_down")
    find("interacting", np.not_equal, "unfocused")
    last_seen = t
    largest = 0
    for i in stored:
        largest = max(largest, i-last_seen)
        last_seen = i
        q = snapshots[i]
        for name in progression(q, initial, item):
            moment(name, i-t)
    largest = max(largest, stop-last_seen)
    proof = ("absent","inactive","substitution","hp_up","shield_up","dialogue",*MATERIAL,*CURRENCY)
    signals = [flags[k] for k in proof if k in flags]
    first_effect = min(signals, default=None)
    for limit in (*HORIZONS, None):
        finish = min(t+limit,stop) if limit else stop
        size = finish-t
        observed = bisect_right(stored,finish)
        complete = bool(next_t < len(a["room"]) or until < len(a["room"])) if limit is None else size == limit
        effect = first_effect is not None and first_effect <= size
        horizon[str(limit) if limit else "next"] = dict(span=size, snapshots=observed, closed=complete,
                                                         effects=effect)
    exact_next = next_t == stop
    same = bool(exact_next and uid and a["interacting"][next_t] == uid)
    continuation = relation(item, stock(snapshots[next_t], uid)) if same else "other"
    appeared = continuation == "active" and item is not None and item["available"]
    # A repeated sighting at the next key does not prove continuous object visibility between snapshots.
    # Mark complete observation separately from the upper bound at a gap of 60.
    stable = bool(appeared and first_effect is None and "moved" not in flags)
    cost = None
    if planned is not None:
        duration = planned - t
        bound = min(stop, planned)
        cost = dict(controls=duration, arrived=planned<=stop,
                    crossed=planned>=until, competing=next_t<=planned and next_t<len(a["room"]),
                    injury_before=bool("taken_up" in flags and flags["taken_up"]<=bound-t),
                    focus_changed=bool("unfocused" in flags and flags["unfocused"]<=bound-t),
                    effect_seen=bool(first_effect and first_effect<=bound-t))
    return dict(next_here=exact_next, next_same=same, offset=next_t-t if exact_next else None,
                next_identity=continuation, new_scene=bool(until < len(a["room"]) and not exact_next),
                first=flags, effect=first_effect, horizon=horizon, largest_gap=largest, retry=stable,
                full_retry=bool(stable and largest <= 1), sampled_retry=bool(stable and largest <= 60),
                review=cost, released_in_epoch=end+1 < until)


def scan(path, a, hz):
    events = groups(a)
    n = len(a["room"])
    epoch = np.cumsum(np.r_[True,(a["room"][1:] != a["room"][:-1]) | (a["map"][1:] != a["map"][:-1])])
    edges = np.flatnonzero(np.r_[False, epoch[1:] != epoch[:-1]]).tolist() + [n]
    visible = np.zeros(n,dtype=bool)
    for t, _ in events:
        visible[t:edges[bisect_right(edges,t)]] = True
    snapshots = load_states(path, a, events, visible)
    times = sorted(snapshots)
    before = a["before"].astype(np.int64)
    perceived = before + a["reading"].astype(np.int64)
    require(np.all(perceived <= a["end"]) and np.all(a["end"][:-1] <= before[1:]), "timing continuity")
    previous = None
    out = []
    for c, (t, last) in enumerate(events):
        snap = snapshots[t]
        uid = int(a["interacting"][t])
        obj = stock(snap, uid)
        available = bool(obj and obj["available"])
        current = dict(t=t, uid=uid, before=int(before[t]), perceived=int(perceived[t]),
                       epoch=int(epoch[t]), available=available)
        gate = gate_observation(previous, current, hz)
        following = events[c+1] if c+1 < len(events) else (n,n)
        next_t = following[0]
        until = edges[bisect_right(edges,t)]
        planned = None
        if gate is not None and gate["short_209"]:
            planned = int(np.searchsorted(perceived, previous["end"]+(209*hz+999)//1000))
            planned = max(planned, previous["t"]+15)
        later = aftermath(a, snapshots, times, t, last, next_t, until, obj, planned)
        duration = last-t+1
        status = ("extended" if duration > 1 else "truncated" if last+1 >= n else "no_focus" if not uid
                  else "unlisted" if not obj else "not_available" if not available
                  else "first" if not gate else "new_epoch" if not gate["same_epoch"]
                  else "previous_no_focus" if not gate["earlier_focus"]
                  else "previous_extended" if gate["earlier_length"] > 1 else "eligible")
        require((status=="eligible") == (duration==1 and last+1<n and bool(gate and gate["eligible"])),
                "retrospective qualification")
        data = dict(t=t, room=int(a["room"][t]), phase=int(epoch[t]), uid=uid, item=obj, command=int(a["held"][t]),
                    kind=obj["kind"] if obj else "", reason=snap.get("why",""), status=status,
                    duration=duration, closed=last+1<n, followed_hold=bool(later["next_here"] and following[1]>next_t),
                    through_release=last+1 < n and int(a["released"][last+1]) & USE != 0,
                    gate=gate, later=later)
        if planned is not None and planned<n:
            later["review"]["wait"] = int(perceived[planned]-perceived[t])/hz
        out.append(data)
        previous = dict(current, end=int(a["end"][t]), duration=duration)
    return out


def quant(v):
    if not v:
        return dict(n=0)
    return dict(n=len(v),low=min(v),median=median(v),high=max(v),total=math.fsum(v))


def evaluate(rows):
    g = [x for x in rows if x["status"]=="eligible"]
    modes = ("original_short","sensed_short","boundary_short","short_200","short_209","earlier_than_15")
    def count(group):
        return dict(n=len(group), delayed={k:sum(x["gate"][k] for x in group) for k in modes},
                    kind=dict(Counter(x["kind"] for x in group)),
                    duration=quant([x["gate"]["prior_duration"] for x in group]),
                    earlier_keys=quant([x["gate"]["steps"] for x in group]),
                    measured=quant([x["gate"]["candidate"] for x in group]),
                    next_same=quant([x["later"]["offset"] for x in group if x["later"]["next_same"]]))
    def stats(r):
        return dict(all=count(r),
               any_repeat=count([x for x in r if x["later"]["next_same"]]),
               identity=count([x for x in r if x["later"]["next_identity"]=="active"]),
               no_effect=count([x for x in r if x["later"]["retry"]]),
               sampled=count([x for x in r if x["later"]["sampled_retry"] and not x["followed_hold"]]),
               complete=count([x for x in r if x["later"]["full_retry"] and not x["followed_hold"]]),
               gate=count([x for x in r if x["item"]["exit"]]),
               hold=count([x for x in r if x["followed_hold"]]),
               change=count([x for x in r if x["later"]["effect"] is not None]),
               reenter=count([x for x in r if x["later"]["effect"] is not None and x["later"]["next_same"]]),
               swift=count([x for x in r if x["later"]["effect"]==1]))
    postponed = [x["later"]["review"] for x in g if x["gate"]["short_209"]]
    return dict(n=len(rows), release_missing=sum(x["closed"] and not x["through_release"] for x in rows),
                truncated=sum(not x["closed"] for x in rows), statuses=dict(Counter(x["status"] for x in rows)),
                kinds=dict(Counter(x["kind"] for x in rows)), primary=stats(g), verified_release=stats([x for x in g if x["through_release"]]),
                horizons={k:dict(seen=sum(x["later"]["horizon"][k]["snapshots"]>0 for x in g),
                          complete=sum(x["later"]["horizon"][k]["closed"] for x in g),
                          observed=count([x for x in g if x["later"]["horizon"][k]["effects"]]),
                          full=count([x for x in g if x["later"]["horizon"][k]["effects"]
                                    and x["later"]["horizon"][k]["closed"]]))
                       for k in ("1","6","30","120","360","next")},
                waits=dict(n=len(postponed),counts={k:sum(v[k] for v in postponed)
                      for k in ("arrived","crossed","competing","injury_before","focus_changed","effect_seen")},
                      steps=quant([v["controls"] for v in postponed if v["arrived"]]),
                      wall=quant([v["wait"] for v in postponed if v["arrived"]])))
