"""Window diagnostics after policy freeze. Group adjacent proposals so one corridor is not 50 successes."""

from common56 import *
from statistics import median
from math import hypot


def summarize(tables, out):
    per = defaultdict(Counter)
    for r in tables["rooms"]:
        tag = r["phase"], r["arm"]
        for field in (
            "shields",
            "loss",
            "heal",
            "overflow",
            "stuck",
            "died",
            "external_repeat_n",
            "external_repeat",
        ):
            per[tag][field] += r.get(field, 0)
    resets = defaultdict(list)
    for r in tables["health-events"]:
        if r["damage"] > 0 and r["external"]:
            resets[r["phase"], r["id"], r["level"], r["uid"]].append(r)
    rows = []
    for group_key, records in resets.items():
        for pre, q in zip(records, records[1:]):
            rows.append(
                dict(
                    phase=q["phase"],
                    id=q["id"],
                    arm=q["arm"],
                    seed=q["seed"],
                    room=q["room"],
                    level=q["level"],
                    source=q["uid"],
                    tick=q["t"],
                    previous=pre["t"],
                    elapsed=q["t"] - pre["t"],
                    dx=round(q["x"] - pre["x"], 5),
                    dy=round(q["y"] - pre["y"], 5),
                    damage=q["damage"],
                    grounded_between=int(pre["t"] < q["first_after_ground"] < q["t"]),
                    fall=int(not q["grounded_before"] and q["vy"] < 0),
                    source_shift=round(
                        hypot(
                            (q["event_x"] or 0) - (pre["event_x"] or 0),
                            (q["event_y"] or 0) - (pre["event_y"] or 0),
                        ),
                        4,
                    ),
                    support_delta=None
                    if q["floor"] is None or pre["floor"] is None
                    else round(q["floor"] - pre["floor"], 4),
                )
            )
    csvout(out / "returns.csv", rows)
    # The predicted path cost belongs to a proposal. The next 90 ticks are measured separately.
    descents = []
    for vk, items in group(tables["intents"], "phase", "id", "level"):
        if not any(q["candidates"] != "[]" for q in items):
            continue
        a = vk["phase"]
        trial = vk["id"]
        level = vk["level"]
        possible = [r for r in items if r["candidates"] != "[]"]
        actual = defaultdict(list)
        for x in tables["health-events"]:
            if x["phase"] == a and x["id"] == trial and x["level"] == level:
                actual[x["t"]].append(x)
        if not possible:
            continue
        p = out / "frames" / f"{a}-{trial:04}.csv.gz"
        with gzip.open(p, "rt", encoding="utf8") as stream:
            trace = list(csv.DictReader(stream))
        cooldown = -1
        for r in possible:
            if r["t"] < cooldown:
                continue
            if r["nav"] not in (
                "backtrack",
                "seek_descent",
                "supported_drop",
                "return_to_fork",
                "probe_lip",
            ):
                continue
            cand = json.loads(r["candidates"])
            t = r["t"]
            side = r["before"] % 3
            option = next(
                (
                    q
                    for q in cand
                    if q["direction"] == (0 if r["before"] == 96 else 1 if side == 2 else -1)
                ),
                None,
            )
            if option is None:
                continue
            cooldown = t + 90
            window = [d for d in trace[t : t + 90] if int(d["level"]) == level]
            landing = next(
                (u for u in window if not int(u["airborne"]) and float(u["y"]) < r["y"] - 0.7), None
            )
            if not window:
                continue
            descents.append(
                dict(
                    phase=a,
                    id=trial,
                    level=level,
                    room=r["room"],
                    arm=r["arm"],
                    t=t,
                    method=r["nav"],
                    interrupted=int(r["before"] != r["after"]),
                    predicted_score=option["feasibility"],
                    risk=option["risk"],
                    uncertainty=option["uncertainty"],
                    eta=option["eta"],
                    x=r["x"],
                    y=r["y"],
                    after_x=window[-1]["x"],
                    after_y=window[-1]["y"],
                    observed=len(window),
                    lower=int(bool(landing)),
                    first_lower=int(landing["t"]) - t if landing else None,
                    hp90=sum(float(u["hp_loss"]) for u in window),
                    alternatives=r["candidates"],
                )
            )
    if descents:
        csvout(out / "detours.csv", descents)
    entries = []
    for k, part in group(tables["intents"], "phase", "arm"):
        danger = [x for x in part if x["risk_change"]]
        entries.append(
            k
            | dict(
                n=len(part),
                impacts=sum(bool(x["warnings"] != "[]") for x in part),
                edited=len(danger),
                extra_dash=sum(6 <= x["after"] <= 8 for x in danger),
                started_dash=sum(x["dash"] and 6 <= x["after"] <= 8 for x in danger),
                manual_jump=sum(3 <= x["after"] <= 5 for x in danger),
                observed_jump=sum(x["jump"] and 3 <= x["after"] <= 5 for x in danger),
                no_ack=sum(not x["received"] for x in danger),
                edits=typed(dict(Counter(x["intervention"] for x in danger))),
            )
        )
    csvout(out / "execution.csv", entries)
