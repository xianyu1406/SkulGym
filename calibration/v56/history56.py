"""Independent raw-stream accounting and historical warning diagnostics. No imports from the audit."""

from common56 import *
from ledger56 import account
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import zipfile, io, statistics

METHODS = ("point", "span", "height_only", "point_surface", "span_surface", "height_only_surface")


def legacy_alerts(s, history):
    if s["grounded"] or s["vy"] >= 0 or s["hp"] <= 0 or s["blocked"]:
        return []
    possible = []
    floor = surface(s)
    for source, entries in history.items():
        signs = set()
        for k in range(9, 21):
            dx = s["footX"] + k * s["vx"] / 60.0
            dy = s["footY"] + k * s["vy"] / 60.0 - k * (k + 1) / 180.0
            belt = [h for h in entries if abs(h[1] - dy) <= 0.6]
            if not belt:
                continue
            for tag, candidates in [
                ("", belt),
                (
                    "_surface",
                    [
                        h
                        for h in belt
                        if floor is not None and h[2] is not None and abs(floor - h[2]) <= 0.6
                    ],
                ),
            ]:
                if not candidates:
                    continue
                offsets = [dx - h[0] for h in candidates]
                signs.add("height_only" + tag)
                if min(offsets) <= 1.2 and max(offsets) >= -1.2:
                    signs.add("span" + tag)
                if min(map(abs, offsets)) <= 1.2:
                    signs.add("point" + tag)
        possible.extend((kind, source) for kind in sorted(signs))
    return possible


def ledger_row(meta, j, level, p, s, out):
    return meta | dict(
        level=level,
        tick=j,
        room=p["map"],
        pre=p["hp"],
        end=s["hp"],
        pre_shield=p["shield"],
        end_shield=s["shield"],
        **{k: v for k, v in out.items() if k != "contacts"},
    )


def forecast(meta, decisions, history, hits, stop):
    result = []
    matches = []
    repeat = [q for q in hits if q["previous"] is not None]
    for name in METHODS:
        windows = history[name]
        used = set()
        late = 0
        short = 0
        false = 0
        for t, src in windows:
            future = [q for q in repeat if q["uid"] == src and 1 <= q["tick"] - t <= 20]
            if any(q["tick"] - t >= 9 for q in future):
                used.add((t, src))
            elif future:
                late += 1
            elif stop - t < 20:
                short += 1
            else:
                false += 1
        leads = []
        for event in repeat:
            runs = [
                event["tick"] - t
                for t, src in windows
                if src == event["uid"] and 9 <= event["tick"] - t <= 20
            ]
            if runs:
                leads.append((event["damage"], max(runs)))
            matches.append(
                meta
                | dict(
                    method=name,
                    tick=event["tick"],
                    uid=event["uid"],
                    damage=event["damage"],
                    lead=max(runs, default=None),
                    alerts=len(runs),
                )
            )
        result.append(
            meta
            | dict(
                method=name,
                decisions=decisions,
                targets=len(repeat),
                target_hp=sum(q["damage"] for q in repeat),
                warned_hits=len(leads),
                warned_hp=sum(h for h, _ in leads),
                alerts=len(windows),
                correct=len(used),
                late=late,
                unknown=short,
                no_hit_in_20=false,
                repeated_alerts=sum(
                    r["alerts"] - 1 for r in matches if r["method"] == name and r["alerts"]
                ),
                first_missed=len(hits) - len(repeat),
            )
        )
    return result, matches


def reconstruction(task):
    case, base, cache = task
    ph = case["phase"]
    idx = int(case["id"])
    file = V55 / ph / case["file"]
    assert sha(file) == case["sha"]
    meta = dict(phase=ph, id=idx, arm=case["arm"], seed=int(case["seed"]), room=case["start"])
    history = defaultdict(list)
    used = defaultdict(list)
    memory = {}
    known = set()
    positions = [None]
    hits = []
    dif = []
    actions = []
    navigation = []
    contactrows = []
    reads = 0
    tot = Counter()
    j = 0
    pre = None
    dc = None
    observed = {}
    path = cache / f"{ph}-{idx:04}.csv.gz"
    with gzip.open(path, "wt", encoding="utf8", newline="", compresslevel=1) as dest:
        writer = csv.writer(dest)
        writer.writerow(
            [
                "t",
                "room_index",
                "hp_before",
                "hp_after",
                "shield_before",
                "shield_after",
                "engine_before",
                "engine_after",
                "hp_loss",
                "restored",
                "shield_use",
                "overflow",
                "unresolved",
                "pre_grounded",
                "pre_vy",
                "held",
                "action",
                "contacts",
            ]
        )
        for raw in stream(file):
            if raw["kind"] == "spawn":
                pre = raw["state"]
                known.update(pre["enemyIds"])
                positions[0] = (pre["footX"], pre["footY"], pre["grounded"])
                continue
            if raw["kind"] == "decision":
                dc = raw
                assert dc["t"] == j
                if not pre["blocked"] and dc["task"] != "transition":
                    reads += 1
                    if ph in ("S1", "N", "F"):
                        for method, src in legacy_alerts(pre, history):
                            used[method].append((j, src))
                actions.append(
                    dict(
                        tick=j,
                        code=dc["code"],
                        nav=dc["nav"],
                        ready=pre["dashReady"],
                        cd=round(42 * pre["dashCd"]),
                        guard=dc.get("defense"),
                        clip=pre["motionClip"],
                        request=int(6 <= dc["code"] <= 8),
                        dash=0,
                        observed=0,
                    )
                )
                if ph == "F" and case["status"] == "timeout":
                    navigation.append(
                        meta
                        | dict(
                            tick=j,
                            nav=dc["nav"],
                            x=pre["footX"],
                            y=pre["footY"],
                            grounded=pre["grounded"],
                            key=dc["code"],
                            aim=(dc.get("path") or {}).get("aim"),
                            uid=dc.get("slot"),
                            landing=typed(dc.get("landing")),
                            ceiling=pre["ceiling"],
                        )
                    )
                continue
            if raw["kind"] != "frame":
                continue
            j += 1
            s = raw["state"]
            level = raw["level"]
            if not raw["transition"]:
                known.update(s["enemyIds"])
            actions[-1]["observed"] += int(s["held"] == wire54(raw["key"]))
            actions[-1]["dash"] += int(
                any(
                    e["kind"] == "start" and e["src"] == pre["playerId"] and e["tag"] == "Dash"
                    for e in s["events"]
                )
            )
            pos = (s["footX"], s["footY"], s["grounded"])
            positions.append(pos)
            book = account(pre, s)
            writer.writerow(
                [
                    j,
                    level,
                    pre["hp"],
                    s["hp"],
                    pre["shield"],
                    s["shield"],
                    pre["taken"],
                    s["taken"],
                    book["damage"],
                    book["heal"],
                    book["shield"],
                    book["overflow"],
                    book["residual"],
                    int(pre["grounded"]),
                    pre["vy"],
                    s["held"],
                    raw["key"],
                    len(book["contacts"]),
                ]
            )
            for k in (
                "damage",
                "heal",
                "shield",
                "overflow",
                "residual",
                "unmatched",
                "identity",
                "untied",
                "taken",
            ):
                tot[k] += book[k]
            tot["abs_residual"] += abs(book["residual"])
            tot["logged_loss"] += raw["loss"]
            tot["logged_heal"] += raw["heal"]
            if book["damage"] != raw["loss"] or book["heal"] != raw["heal"] or book["residual"]:
                dif.append(
                    ledger_row(meta, j, level, pre, s, book)
                    | dict(
                        original_loss=raw["loss"],
                        original_heal=raw["heal"],
                        receipts=typed(book["contacts"]),
                    )
                )
            for q in book["contacts"]:
                uid = q["uid"]
                classified = "actor" if uid in known else "unbound" if uid else "missing_id"
                positive = q["damage"] > 0
                rec = meta | dict(level=level, tick=j, area=pre["map"], binding=classified, **q)
                contactrows.append(rec)
                if positive and uid:
                    tot["linked"] += 1
                if not positive or uid in known or q["channel"] != "Ranged":
                    continue
                k = (level, uid)
                previous = memory.get(k) if uid else None
                grounded = not pre["grounded"] and pre["vy"] < 0
                span = positions[previous : j + 1] if previous is not None else []
                back = None
                if previous is not None:
                    x, y, _ = positions[previous]
                    back = math.hypot(pos[0] - x, pos[1] - y)
                impact = rec | dict(
                    previous=previous,
                    x=pos[0],
                    y=pos[1],
                    floor=surface(s),
                    pre_y=pre["footY"],
                    pre_vy=pre["vy"],
                    fall=int(grounded),
                    grounded_between=any(z[2] for z in span[1:-1]) if span else None,
                    travel=max(
                        (math.hypot(z[0] - span[0][0], z[1] - span[0][1]) for z in span),
                        default=None,
                    ),
                    return_distance=back,
                    ready=pre["dashReady"],
                    cd=pre["dashCd"],
                    decision=dc["t"],
                    nav=dc["nav"],
                    defense=dc.get("defense"),
                    decision_ready=actions[-1]["ready"],
                    pre_action=pre["motionClip"],
                    key=raw["key"],
                    held=s["held"],
                    ray=pre["rays"][12],
                )
                hits.append(impact)
                if uid:
                    memory[k] = j
                    if grounded:
                        history[uid].append((pos[0], pos[1], surface(s)))
            if raw["arrived"]:
                known = set(s["enemyIds"])
                history.clear()
                memory.clear()
            pre = s
    assert j == int(case["length"]) and abs((100 + tot["heal"] - tot["damage"]) - pre["hp"]) < 1e-5
    totals = meta | dict(
        status=case["status"],
        frames=j,
        **dict(tot),
        end_hp=pre["hp"],
        decisions=reads,
        dash_requests=sum(q["request"] for q in actions),
        dash_started=sum(q["dash"] for q in actions),
        confirmed=sum(bool(q["request"] and q["dash"]) for q in actions),
        revisits=sum(q["guard"] == "revisit" for q in actions),
    )
    warnings, leads = forecast(meta, reads, used, hits, j) if ph in ("S1", "N", "F") else ([], [])
    tail = []
    if navigation:
        xx = [p[0] for p in positions[-800:]]
        recent = [v for v in navigation if v["tick"] >= j - 800]
        tail = [
            meta
            | dict(
                remaining=pre["enemyCount"],
                kills=pre["kills"],
                span=max(xx) - min(xx),
                switches=sum(a["uid"] != b["uid"] for a, b in zip(recent, recent[1:])),
                moves=typed(Counter(a["nav"] for a in recent)),
            )
        ]
    return dict(
        runs=[totals],
        adjustments=dif,
        unbound=hits,
        contacts=contactrows,
        warnings=warnings,
        leads=leads,
        tails=tail,
        route_windows=navigation,
        receipts=[meta | q for q in actions if q["request"] or q["dash"]],
    )


def compare(dest):
    with zipfile.ZipFile(OUT / "SkulGym-V5.5-Audit.zip") as z:

        def table(n):
            return list(
                csv.DictReader(io.StringIO(z.read("data/" + n + ".csv").decode("utf-8-sig")))
            )

        for a, b, fields, keys in [
            (
                "runs",
                "runs",
                {
                    "health_down": "damage",
                    "health_up": "heal",
                    "frames": "frames",
                    "shield": "shield",
                    "lethal_excess": "overflow",
                },
                ["phase", "id"],
            ),
            (
                "accounting",
                "adjustments",
                {"health_down": "damage", "health_up": "heal", "taken_delta": "taken"},
                ["phase", "id", "tick"],
            ),
            (
                "prediction",
                "warnings",
                {
                    k: k
                    for k in "targets target_hp decisions warned_hits warned_hp alerts correct late unknown no_hit_in_20".split()
                },
                ["phase", "id", "method"],
            ),
        ]:
            ref = table(a)
            local = csvread(dest / (b + ".csv"))
            key = lambda row: tuple(row[k] for k in keys)
            index = {key(q): q for q in local}
            diff = [
                (key(r), v, r[k], index.get(key(r), {}).get(v))
                for r in ref
                for k, v in fields.items()
                if key(r) not in index or float(r[k]) != float(index[key(r)][v])
            ]
            print("comparison", a, len(ref), len(local), len(diff), diff[:3], flush=True)
            if diff:
                write(dest / (a + "-differences.json"), diff)


def audit(dest):
    dest.mkdir(exist_ok=True, parents=True)
    cache = dest / "frames"
    cache.mkdir(exist_ok=True)
    cases = csvread(V55 / "results/episodes.csv")
    grouped = defaultdict(list)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for i, chunk in enumerate(pool.map(reconstruction, [(c, dest, cache) for c in cases])):
            for name, part in chunk.items():
                grouped[name].extend(part)
            if i % 40 == 39:
                print("checked", i + 1, flush=True)
    for k, v in grouped.items():
        csvout(dest / (k + ".csv"), v)
    for g, r in group(grouped["runs"], "phase"):
        print(
            g,
            *(
                sum(a.get(k, 0) for a in r)
                for k in (
                    "damage",
                    "heal",
                    "overflow",
                    "shield",
                    "residual",
                    "unmatched",
                    "linked",
                    "frames",
                )
            ),
        )
    compare(dest)


if __name__ == "__main__":
    audit(OUT / "history")
