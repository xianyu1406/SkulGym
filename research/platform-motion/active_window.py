"""Diagnostic only. Signal inputs stop before the button and the next sample.

Loop over current poses first. Do not use future shape continuity, the player's
future velocity or contact outcomes to decide which signals exist. A miss
can be a successful dodge and a readiness bit does not certify an action.
"""
from collections import Counter, defaultdict
import math

from cooldown_receipts import crosscheck, on, read_access, reason
from joint_evidence import distribution
from swept_observation import contact, rectangle
from threat_stream import bits, require, stream

HORIZONS = (1, 3, 6, 12)
WINDOWS = ((3, 6), (3, 12), (1, 12), (3, 22))
VISIBLE = ("active", "any", "warning")


def arrival(body, shape, steps=22):
    start = shape[2:6]
    dx, dy = shape[6:8]
    end = tuple(v + steps * (dy if i % 2 else dx) for i, v in enumerate(start))
    q = contact(body, body, start, end)
    if q is None:
        return None
    eta = steps * q[0]
    return dict(id=shape[0], active=bool(shape[-1]), eta=eta, step=max(1, math.ceil(eta - 1e-9)))


def cues(a, action):
    crosscheck(a, action)
    if not (a["box"] and a["source"] and bits(a, "valid") and a["sampled"] == 262143):
        return None
    body = rectangle(a)
    all_hits = sorted((z for r in a["box"] if (z := arrival(body, r)) is not None),
                      key=lambda d: (d["eta"], d["id"]))
    active = [h for h in all_hits if h["active"]]
    usable = not bits(a, "blocked") and not bits(a, "dialog")
    can = usable and on(action, "ready") and not on(action, "evading") and not a["held"] & 32
    swap = usable and on(action, "swap") and not a["held"] & 512
    return dict(t=a["t"], room=a["room"], source=a["source"], usable=usable, shield=a["shield"],
                evading=on(action, "evading"), invulnerable=on(action, "invulnerable"),
                free=not on(action, "evading") and not on(action, "invulnerable"),
                dash=can, swap=swap, wait=action["dash_cd"], swap_delay=action["swap_cd"], why=reason(action),
                active=active[0]["step"] if active else None, any=all_hits[0]["step"] if all_hits else None,
                eta=active[0]["eta"] if active else None, all_eta=all_hits[0]["eta"] if all_hits else None,
                warning=1 if a["moving"] & 2 else None,
                ids=[r[0] for r in a["box"]], active_ids=[r[0] for r in a["box"] if r[-1]],
                active_id=active[0]["id"] if active else None)


def dash_edge(x):
    return bool(x["key"] & 32 and not x["held"] & 32)


def observed(rows, t, span):
    a = rows[t]
    for j in range(t + 1, t + 1 + span):
        if j == len(rows):
            return j - t - 1, "end"
        b = rows[j]
        if b["room"] != a["room"] or b["player"] != a["player"]:
            return j - t - 1, "identity"
        if b["sampled"] != 262143 or rows[j-1]["key"] != b["held"]:
            return j - t - 1, "readback"
    return span, "full"


def actual(rows, t):
    a = rows[t]
    depth, status = observed(rows, t, 7)
    onset, replace = None, None
    for j in range(1, depth + 1):
        if bits(rows[t + j], "evading") and not bits(rows[t + j - 1], "evading"):
            onset = j
            break
        if dash_edge(rows[t + j]):
            replace = j
            break
    return dict(t=t, ack=depth > 0, lag=onset, replacement=replace, depth=depth, cut=status,
                already=bits(a, "evading"), early=bool(a["moving"] & 2))


def has(v, name, k):
    return v[name] is not None and v[name] <= k


def follow(rows, t, v, hits):
    n, cut = observed(rows, t, max(HORIZONS))
    a = rows[t]
    b = rows[t + 1] if n else None
    next_ids = set() if not b or b["source"] != v["source"] else {k[0] for k in b["box"]}
    same = [j for j in range(1, n + 1) if (t + j, v["room"], v["source"]) in hits]
    guards = [j for j in range(1, n + 1) if bits(rows[t + j], "evading") or bits(rows[t + j], "invulnerable")]
    pressed = [j for j in range(n) if dash_edge(rows[t + j])]
    return dict(available=n, reason=cut, same=same, protected=min(guards, default=None), pressed=min(pressed, default=None),
                dash_now=dash_edge(a), swap_now=bool(a["key"] & 512 and not a["held"] & 512),
                vanished=bool(b and not set(v["ids"]) & next_ids),
                selected_gone=bool(b and v["active_id"] is not None and v["active_id"] not in next_ids))


def diagnose(event, signals, dashes):
    t = event["t"]
    before = []
    for j in range(1, 23):
        r = signals.get(t - j)
        if r is None or r["room"] != event["room"] or r["source"] != event["owner"]:
            continue
        before.append(dict(lead=j, **r))
    options = []
    for low, high in WINDOWS:
        group = [r for r in before if low <= r["lead"] <= high and r["free"]]
        stats = {}
        for method in VISIBLE:
            alarms = [r for r in group if has(r, method, high)]
            point = [r for r in alarms if method != "warning" and abs(r[method] - r["lead"]) <= 1]
            exact = [r for r in point if r[method] == r["lead"]]
            checks = {}
            for category, subset in (("any", alarms), ("within_one", point), ("exact", exact)):
                checks[category] = dict(positive=bool(subset), dash=any(y["dash"] for y in subset),
                    swap=any(y["swap"] for y in subset), free_action=any(y["dash"] or y["swap"] for y in subset),
                    earliest=max((y["lead"] for y in subset), default=None),
                    earliest_action=max((y["lead"] for y in subset if y["dash"] or y["swap"]), default=None))
            stats[method] = checks
        options.append(dict(low=low, high=high, signals=len(group), dash=any(r["dash"] for r in group),
                            swap=any(r["swap"] for r in group), methods=stats))
    prev = event["previous"]
    recent = dashes.get(prev)
    early = [r for r in before if prev is not None and r["t"] <= prev]
    first = before[0] if before and before[0]["lead"] == 1 else None
    active = bool(first and first["active"] == 1 and first["free"])
    return dict(t=t, room=event["room"], source=event["owner"], damage=event["amount"],
                first=first, matched=active, events=options, prior=before, latest=recent,
                previous_lead=event["previous_age"], earlier_signal=any(v["active"] is not None for v in early),
                at_or_before=any(v["active"] is not None and v["free"] and v["dash"] for v in early),
                post_dash=any(prev is not None and v["t"] > prev and v["active"] is not None for v in before))


def review(rows, access, events):
    require(len(rows) == len(access), "access observations")
    markers, movements = {}, {}
    for t, (row, v) in enumerate(zip(rows, access, strict=True)):
        require(t == row["t"] == v["t"], "clock")
        ready = cues(row, v)
        if ready is not None:
            markers[t] = ready
        if dash_edge(row):
            movements[t] = actual(rows, t)
    known = {(ev["t"], ev["room"], ev["owner"]): ev for ev in events if ev["readable"]}
    require(len(known) == sum(bool(e["readable"]) for e in events), "injury ownership")
    samples = []
    for t, r in markers.items():
        outcome = follow(rows, t, r, known)
        samples.append(dict(cue=r, outcome=outcome))
    events_linked = [diagnose(event, markers, movements) for event in known.values()]
    return dict(controls=len(rows), in_view=sum(bool(x["box"]) for x in rows), total_hurt=len(events),
                samples=samples, injuries=events_linked, requests=[dict(v, cue=markers[t]) for t, v in movements.items() if t in markers])


def breakdown(inputs):
    all_times = [s for q in inputs for s in q["samples"]]
    no_guard = [s for s in all_times if s["cue"]["free"]]
    outcomes = [r for q in inputs for r in q["injuries"]]
    commands = [r for q in inputs for r in q["requests"]]
    n = sum(q["controls"] for q in inputs)
    timed = {}
    for k in HORIZONS:
        quality = {}
        for strategy in VISIBLE:
            group = [s for s in no_guard if has(s["cue"], strategy, k)]
            complete = [s["outcome"] for s in group if s["outcome"]["available"] >= k]
            count = lambda key: sum(f[key] is not None and f[key] <= k for f in complete)
            quality[strategy] = dict(signals=len(group), confirmed=len(complete), censored=len(group) - len(complete),
                hit=sum(any(t <= k for t in f["same"]) for f in complete),
                with_dash=sum(z["cue"]["dash"] for z in group),
                with_swap=sum(z["cue"]["swap"] for z in group),
                with_any=sum(z["cue"]["dash"] or z["cue"]["swap"] for z in group),
                dash_now=sum(f["dash_now"] for f in complete), evaded_or_immune=count("protected"),
                gone_next=sum(f["vanished"] for f in complete), selected_gone=sum(f["selected_gone"] for f in complete))
            # Count observed signal/response coincidences, never inferred saves.
            quality[strategy]["available_at_hit"] = sum(
                s["outcome"]["available"] >= k and (s["cue"]["dash"] or s["cue"]["swap"]) and
                any(t <= k for t in s["outcome"]["same"]) for s in group)
        timed[str(k)] = quality
    linked = [x for x in outcomes if x["matched"]]
    conditions = {"all": outcomes, "match_one": linked, "miss_one": [x for x in outcomes if not x["matched"]]}
    windows = {}
    for key, cases in conditions.items():
        results = {}
        for i, (lo, hi) in enumerate(WINDOWS):
            rows = [r["events"][i] for r in cases]
            window = dict(n=len(rows), per_event=len([v for v in rows if v["signals"]]),
                          dash=sum(v["dash"] for v in rows), swap=sum(v["swap"] for v in rows))
            for strategy in VISIBLE:
                modes = ("any",) if strategy == "warning" else ("any", "within_one", "exact")
                window[strategy] = {
                    mode: {f: sum(v["methods"][strategy][mode][f] for v in rows)
                           for f in ("positive", "dash", "swap", "free_action")} for mode in modes}
            results[f"{lo}-{hi}"] = window
        windows[key] = results
    exact = {}
    for lead in range(1, 7):
        cases = [r for e in outcomes for r in e["prior"] if r["lead"] == lead and r["free"]]
        arrivals = [r for r in cases if r["active"] is not None]
        exact[str(lead)] = dict(observed=len(cases), predicted=len(arrivals),
            exact=sum(r["active"] == lead for r in arrivals),
            within_one=sum(abs(r["active"] - lead) <= 1 for r in arrivals),
            with_resource=sum(abs(r["active"] - lead) <= 1 and (r["dash"] or r["swap"]) for r in arrivals),
            error=distribution([r["active"] - lead for r in arrivals]))
    early = [r["latest"] for r in linked if r["latest"]]
    return dict(n=n, segments=len(inputs), visible=sum(q["in_view"] for q in inputs),
        positive=sum(q["total_hurt"] for q in inputs), samples=len(all_times), unprotected=len(no_guard),
        related=len(outcomes), one=len(linked), one_with_dash=sum(x["first"]["dash"] for x in linked),
        one_with_swap=sum(x["first"]["swap"] for x in linked),
        one_with_action=sum(x["first"]["dash"] or x["first"]["swap"] for x in linked),
        waiting=dict(Counter(x["first"]["why"] for x in linked)),
        prior_requests=len(early), prior_warning=sum(x["early"] for x in early),
        earlier_signal=sum(x["earlier_signal"] for x in linked), post_dash=sum(x["post_dash"] for x in linked),
        prior_with_onset=sum(x["lag"] is not None for x in early),
        alarm=timed, windows=windows, exact=exact, issued=len(commands),
        received=sum(q["ack"] for q in commands),
        onset=distribution([q["lag"] for q in commands if q["lag"] is not None]),
        interrupted=sum(q["replacement"] is not None for q in commands),
        truncated=sum(q["cut"] != "full" and q["lag"] is None and q["replacement"] is None for q in commands))


def collect(play, events):
    rows = list(stream(play / "threat-inputs.bin", {}))
    access = list(read_access(play / "availability.bin"))
    return review(rows, access, events)
