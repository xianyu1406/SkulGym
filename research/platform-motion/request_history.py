"""Separate requested support changes, time away and interruption on measured controls."""
from __future__ import annotations

import math
from shadow_contacts import load
from player_continuity import analyze


def summarize(commands, initial):
    """Only adjacent, known requests can certify a direct transition."""
    if initial < 0:
        raise ValueError("initial goal")
    spans, transitions, interrupted = [], [], []
    last = seen = None
    off = missing = idle = keep = longest = 0
    away_at = resumed = None
    for i, command in enumerate(commands):
        if command["requested"] not in ("0", "1"):
            raise ValueError("request flag")
        value = int(command["to"]) if command["requested"] == "1" else None
        if i == 0 and value != initial:
            raise ValueError("initial goal mismatch")
        if value is None:
            idle += 1
            label = "paused"
        elif value < 0:
            missing += 1
            label = "unbound"
        elif value == initial:
            keep += 1
            label = "initial"
            if resumed is None and away_at is not None:
                resumed = i
        else:
            label = "other"
            off += 1
            if away_at is None:
                away_at = i
        if spans and (spans[-1]["kind"], spans[-1]["support"]) == (label, value):
            spans[-1]["end"] = i + 1
        else:
            spans.append(dict(start=i, end=i + 1, kind=label, support=value))
        if label == "other":
            longest = max(longest, spans[-1]["end"] - spans[-1]["start"])
        if value is not None and value >= 0:
            if seen is not None and seen != value:
                (transitions if last is not None else interrupted).append([i, seen, value])
            seen = last = value
        else:
            last = None
    total = keep + off + idle + missing
    if not (sum(v["end"] - v["start"] for v in spans) == len(commands) == total):
        raise ValueError("denominators")
    return dict(steps=total, original=keep, other=off, idle=idle, unbound=missing,
                first_away=away_at, first_back=resumed, longest_other_run=longest,
                direct_changes=transitions, different_after_gap=interrupted, spans=spans)


def reconstruct(frames, trigger):
    raw = analyze(frames, trigger)
    begin, initial = trigger["tick"], trigger["goal"]
    result = {}
    for identity, chain in raw.items():
        n = chain["window"]["confirmed_until"]
        # State k+1 is the independent confirmation for the action at k.
        commands = [frames[begin+i] for i in range(n)]
        history = summarize(commands, initial)
        if (history["other"] + history["unbound"] != chain["changed_request_steps"] or
                history["idle"] != chain["without_request"]):
            raise ValueError("incompatible earlier denominator")
        before = chain["goal_at"] if chain["goal_at"] is not None else n
        history["until_original"] = summarize(commands[:before], initial)
        history["through"] = n
        initial_state = frames[begin]
        end_state = frames[begin+n]
        for name in ("damageTaken", "kills"):
            delta = float(end_state[name]) - float(initial_state[name])
            if not math.isfinite(delta) or delta < 0:
                raise ValueError("invalid cumulative " + name)
            history[name] = delta
        history["head_swaps"] = chain["changes"]
        history["goal_hit"] = chain["goal_at"]
        history["via"] = chain["via"]
        result[identity] = history
    return result


def inspect(path, trigger):
    start = trigger["tick"]
    frames = {}
    for r in load(path):
        k = int(r["tick"])
        if start <= k <= start + 240:
            if k in frames:
                raise ValueError("duplicate control")
            frames[k] = r
    return reconstruct(frames, trigger)
