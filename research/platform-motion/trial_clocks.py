"""Independent replay of three clock arms on their own real request histories."""
from acknowledged_use import lookup
from action_outcomes import f32, amount, require, clock_issue, flag
from air_handover import digest, read_table
from receiver_interval import gates

POLICIES = {"observe": "original", "apply": "full", "receipt": "short"}


def actual_reference(mode, first, receipt, now):
    require(mode in POLICIES, "unknown timing arm")
    if mode == "apply":
        return receipt
    if mode == "receipt" and f32(now-receipt) < f32(.2):
        return receipt
    return first


def replay(events, proposals, states, marks, mode):
    require(mode in POLICIES, "invalid policy")
    seen = -1
    issued = -1
    origin = f32(-60.)
    accepted = []
    blocked = []
    all_eligible = []
    pairs = set()
    for request, clocks in zip(events, proposals, strict=True):
        t = int(request["tick"])
        require(0 <= t < len(states) and t >= seen, "invalid request chronology")
        seen = t
        s = states[t]
        require(s["tick"] == request["tick"] and s["room"] == clocks["room"]
                and all(request[k] == clocks[k] for k in ("tick", "last", "previous")), "frame binding")
        clock_issue(request)
        now = f32(amount(clocks["now"]))
        require(now == f32(amount(request["clock"])) and origin == f32(amount(clocks["original"])),
                "clock history")
        prev = int(request["last"])
        prior = marks.get(prev)
        confirmed = bool(prev == issued and prior and prev < t and prior[0] == int(s["room"])
                         and origin < prior[2] <= now)
        stamp = prior[2] if confirmed else origin
        pair = (issued, prior[1]) if confirmed else (-1,0)
        require((int(clocks["ack"]), int(clocks["object"])) == pair and
                f32(amount(clocks["later"])) == stamp, "independent receipt")
        ready = (t-prev >= 15 and not int(request["previous"]) & 2048)
        options = gates(now,origin,ready,stamp if confirmed else None)
        chosen = actual_reference(mode,origin,stamp,now)
        require(chosen == f32(amount(clocks["effective"])) == f32(amount(request["former"])),
                "selected timing source")
        for field, key in (("before","original"), ("after","full"), ("shorter","short")):
            require(options[key] == flag(clocks,field), "independent policy comparison")
        sent = options[POLICIES[mode]]
        require(sent == flag(clocks,"selected") == flag(request,"fire"), "decision and issue")
        if confirmed:
            pairs.add(prev)
        if options["original"]:
            q = dict(t=t, prior=prev, target=int(s["focus"]), room=int(s["room"]), stamp=stamp,
                     original=origin, now=now, receiver=pair[1], choices=options, released=sent)
            all_eligible.append(q)
            if not sent:
                require(confirmed, "additional delay without a receipt")
                blocked.append(q)
        if sent:
            require(issued < t, "duplicate accepted request")
            accepted.append(t)
            issued, origin = t, now
    return dict(mode=mode, calls=len(events), receipts=len(marks), used=len(pairs),
                eligible=all_eligible, accepted=accepted, changed=len(blocked),
                offered=len({q["prior"] for q in blocked}),
                deferred={opt:sum(not r["choices"][opt] for r in all_eligible)
                          for opt in ("short","full")})


def audit(folder):
    mode = (folder/"use-mode.txt").read_text("utf-8-sig").strip()
    states = list(read_table(folder/"outcomes.tsv"))
    arrivals = list(read_table(folder/"hand-events.tsv"))
    actions = list(read_table(folder/"use-requests.tsv"))
    clocks = list(read_table(folder/"use-feedback.tsv"))
    result = replay(actions, clocks, states, lookup(arrivals,states), mode)
    result["proof"] = {k:digest(folder/k) for k in ("use-mode.txt","use-feedback.tsv","hand-events.tsv",
                                                     "use-requests.tsv","outcomes.tsv")}
    accepted = set(result["accepted"])
    rising = {i for i,s in enumerate(states) if int(s["mask"]) & 2048
              and (i==0 or not (int(states[i-1]["mask"]) & 2048))}
    result.update(no_edge=sorted(accepted-rising), outside=sorted(rising-accepted))
    return result
