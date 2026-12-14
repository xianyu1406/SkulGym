"""Attribute individual on-hit effects by source, projectile and native naming.
Character level, drop rarity, room identity and success are never valuation inputs.
"""

from basech import *
from collections import Counter, defaultdict


def measure(case):
    n, index = case.split("/")
    v = runs(n, False)[int(index)]
    f = batch(n) / v["file"]
    assert v["status"] not in ("technical", "active") and sha(f) == v["sha256"]
    zones = {q["room"]: q["kind"] for q in v["regions"]}
    rows = defaultdict(Counter)
    arcs = {}
    t = 0
    with gzip.open(f, "rb") as fp:
        for line in fp:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if b'"kind":"fire"' not in line and b'"outgoing":[{' not in line:
                continue
            e = json.loads(line)
            s = e["state"]
            if e["transition"] or zones.get(s["room"]) not in ("mid", "combat", "boss"):
                continue
            uid = s["playerId"]
            for event in s["events"]:
                if event["kind"] == "fire" and event["shot"]:
                    arcs[event["shot"]] = (
                        event["key"].split("(")[0],
                        event["src"],
                        event["move"],
                        s["room"],
                    )
            for hit in e.get("outgoing", ()):
                if hit["origin"] == "unassigned" or hit["debit"] <= 0:
                    continue
                kind = hit["tag"]
                token = next(q for q in s["events"] if q["id"] == hit["health_event"])
                assert (
                    token["src"] == hit["source"]
                    and token["dst"] == hit["actor"]
                    and token["shot"] == hit["shot"]
                )
                row = rows[(s["room"], tuple(s["items"]))]
                row[kind] += hit["debit"]
                row[kind + "_n"] += 1
                if kind != "Item":
                    continue
                label, sender, movement, here = arcs.get(hit["shot"], ("", 0, 0, None))
                if (
                    label
                    and here == s["room"]
                    and hit["source"] == sender == uid
                    and movement == hit["move"]
                    and label in s["items"]
                ):
                    row[label] += hit["debit"]
                    row[label + "_n"] += 1
                if hit["gear"] and hit["gear"] in s["items"] and hit["source"] != uid:
                    row[hit["gear"]] += hit["debit"]
                    row[hit["gear"] + "_n"] += 1
    assert t == v["frames"]
    return [
        dict(
            run=case,
            seed=v["seed"],
            digest=v["sha256"],
            visit=k,
            mode=zones[k],
            bag=list(bag),
            evidence=dict(row),
        )
        for (k, bag), row in rows.items()
        if row["Basic_n"]
    ]


def build(tag, cases):
    path = LOG / "market" / tag
    path.mkdir(parents=True, exist_ok=False)
    records = []
    seal(
        path / "plan.json",
        dict(
            cases=cases,
            source=sha(Path(__file__)),
            method="Direct projectile debit by exact revealed item name, source, move, room and shot identity. Developmental episodes only. No causal win claim.",
        ),
    )
    for case in cases:
        records.extend(measure(case))
        print(case, len(records), flush=True)
    seal(path / "observed.json", records)
    rows = []
    for item in sorted({v for row in records for v in row["bag"]}):
        supported = [r for r in records if item in r["bag"]]
        for mode in ("combat", "mid", "boss", "all"):
            sel = [r for r in supported if mode == "all" or r["mode"] == mode]
            if not sel:
                continue
            count = sum(r["evidence"]["Basic_n"] for r in sel)
            dmg = sum(r["evidence"]["Basic"] for r in sel)
            bonus = sum(r["evidence"].get(item, 0) for r in sel)
            hits = sum(r["evidence"].get(item + "_n", 0) for r in sel)
            item_loss = sum(r["evidence"].get("Item", 0) for r in sel)
            rows.append(
                dict(
                    item=item,
                    mode=mode,
                    blocks=len(sel),
                    episodes=len({q["run"] for q in sel}),
                    seeds=len({q["seed"] for q in sel}),
                    basic=count,
                    basic_debit=dmg,
                    item_debit=item_loss,
                    named_debit=bonus,
                    links=hits,
                    per_hit=bonus / count,
                    ratio=bonus / dmg,
                )
            )
    csvout(path / "ratios.csv", rows)
    qualified = {
        r["item"]: dict(
            ratio=r["ratio"], per_hit=r["per_hit"], hits=r["links"], episodes=r["episodes"]
        )
        for r in rows
        if r["mode"] == "mid"
        and r["seeds"] >= 2
        and r["episodes"] >= 3
        and r["links"] >= 80
        and r["basic"] >= 200
    }
    seal(
        path / "estimates.json",
        dict(
            method="Effective extra item damage / observed basic attack damage; min 80 exact links and 200 paid normal attacks in 3 dev episodes and 2 seeds. No zero from unlabeled items.",
            evidence=sha(path / "ratios.csv"),
            named=qualified,
        ),
    )
    print(qualified, flush=True)


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2:])
