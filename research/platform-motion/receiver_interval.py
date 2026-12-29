"""Replay receipt-aware interaction proposals on the observed time line.

The clock comparison never reads the action's own response. Calls and later
segments are joined only after the decisions have been made.
"""
from collections import Counter

from acknowledged_use import lookup, decisions
from action_outcomes import amount, f32, flag, require, clock_issue
from air_handover import read_table


def gates(now, original, ready, completion=None):
    """Always retain the original issue delay, even with a receiver timestamp."""
    values = [now, original] + ([] if completion is None else [completion])
    values = [f32(amount(x)) for x in values]
    now, original = values[:2]
    require(now >= original and (len(values) == 2 or original < values[2] <= now), "invalid time origin")
    old = bool(ready and f32(now-original) >= f32(.209))
    extra = f32(now-values[2]) if len(values)>2 else None
    nine = old and (extra is None or extra >= f32(.209))
    zero = old and (extra is None or extra >= f32(.200))
    require(nine <= zero <= old, "policy order")
    return dict(original=old, full=nine, short=zero, extra=extra)


def replay(rows, states, marks, mode):
    require(mode in ("observe", "apply"), "clock mode")
    sent = -1
    origin = f32(-60.)
    latest = -1
    requests = []
    accepted = {}
    for i, r in enumerate(rows):
        tick = int(r["tick"])
        require(latest <= tick < len(states), "request order")
        latest = tick
        now = f32(amount(r["clock"]))
        last = int(r["last"])
        st = states[tick]
        require(tick == int(st["tick"]), "control id")
        hint = marks.get(last)
        has = bool(hint and last == sent and last < tick and origin < hint[2] <= now and
                   int(st["room"]) == hint[0])
        legal = tick-last >= 15 and not int(r["previous"]) & 2048
        g = gates(now, origin, legal, hint[2] if has else None)
        current = g["full"] if mode == "apply" else g["original"]
        clock_issue(r)
        require(flag(r,"fire") == current and f32(amount(r["former"])) ==
                (hint[2] if mode=="apply" and has else origin), "issued policy mismatch")
        row = dict(index=i, t=tick, selected=current, prior=last,
                   target=hint[1] if has else None, decision=g)
        requests.append(row)
        if current:
            require(tick not in accepted, "multiple accepted requests at one tick")
            accepted[tick] = row
            sent, origin = tick, now
    return requests, accepted


def join(previous_episodes, accepted):
    used = set()
    out = []
    for e in previous_episodes:
        require(e["entire"], "missing button confirmation")
        t = e["t"]
        req = accepted.get(t)
        if req:
            require(t not in used, "duplicate action label")
            used.add(t)
        calls = [source for _,source in e["calls"]]
        focused = bool(e["object"])
        short = e["channel"]=="tap"
        label = e["original"]
        if short and focused:
            require(label in ("called","not_observed"), "missing original response classification")
        out.append(dict(t=t, kind=e["kind"], focus=focused, tap=short, status=label,
                        calls=calls, classified=bool(short and focused),
                        request=req, paired=bool(req and req["target"] is not None)))
    return out, sorted(set(accepted).difference(used))


def run(folder, previous):
    mode = (folder/"use-mode.txt").read_text("utf-8-sig").strip() if (folder/"use-mode.txt").exists() else "observe"
    states = list(read_table(folder/"outcomes.tsv"))
    hands = list(read_table(folder/"hand-events.tsv"))
    marks = lookup(hands,states)
    rows = list(read_table(folder/"use-requests.tsv"))
    proposals, accepted = replay(rows, states, marks, mode)
    if (folder/"use-feedback.tsv").exists():
        direct = decisions(list(read_table(folder/"use-feedback.tsv")),rows,states,marks,mode)
        require([(q["tick"],q["source"]) for q in direct] ==
                [(q["t"],q["prior"]) for q in proposals if q["decision"]["original"] and
                   not q["decision"]["full"]], "independent clock comparison")
    events, unused = join(previous, accepted)
    return dict(mode=mode, receivers=len(marks), requests=proposals, events=events, unmapped=unused)


def counts(sessions):
    proposals = [(s["tag"],p) for s in sessions for p in s["requests"]]
    events = [v for s in sessions for v in s["events"]]
    observations = [v for v in events if v["classified"]]
    def proposal(k):
        held = [(key,v) for key,v in proposals if v["decision"]["original"] and not v["decision"][k]]
        return dict(blocked=len(held), sources=len({(key,v["prior"]) for key,v in held}),
                    applied=sum(not x["selected"] for _,x in held))
    def event(rows):
        active = [v["request"] for v in rows if v["request"] is not None]
        return dict(n=len(rows), generic=len(active), paired=sum(v["paired"] for v in rows),
                    response=dict(Counter(k for v in rows for k in v["calls"])),
                    blocked={k:sum(not r["decision"][k] for r in active) for k in ("full","short")})
    return dict(sessions=len(sessions), requests=len(proposals), sent=sum(q["selected"] for _,q in proposals),
                unmatched=sum(len(s["unmapped"]) for s in sessions), proposed=sum(x["decision"]["original"] for _,x in proposals),
                proposals={k:proposal(k) for k in ("full","short")},
                actions=len(events), holds=sum(not v["tap"] for v in events), unfocused=sum(not v["focus"] for v in events),
                known=event(observations), called=event([v for v in observations if v["status"]=="called"]),
                absent=event([v for v in observations if v["status"]=="not_observed"]))
