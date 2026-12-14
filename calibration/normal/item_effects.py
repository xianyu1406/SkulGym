"""Empirical, retrospective item checks. Co-occurrence is not attribution.
Record all intervals eligible before any comparison of item combinations.
"""

from basech import *
from collections import Counter, defaultdict


def measure(job):
    f = ROOT / job["source"]
    assert sha(f) == job["sha"]
    v = read(f.parent / "session.json")["trials"][job["i"]]
    record = {}
    modes = {q["room"]: q["kind"] for q in v["regions"]}
    count = 0
    active = False
    with gzip.open(f, "rb") as stream:
        for l in stream:
            if l.startswith(b'{"kind":"decision"'):
                active = b'"task":"fight"' in l or b'"task":"boss"' in l
                continue
            if not l.startswith(b'{"kind":"frame"'):
                continue
            count += 1
            if not active or b'"outgoing":[{' not in l:
                continue
            e = json.loads(l)
            s = e["state"]
            if e["transition"]:
                continue
            key = (s["room"], tuple(s["items"]))
            if key not in record:
                record[key] = Counter()
            c = record[key]
            hits = {a["id"]: a for a in s["events"] if a["kind"] == "health"}
            for a in e["outgoing"]:
                if a["origin"] == "unassigned":
                    continue
                h = hits[a["health_event"]]
                assert h["src"] == a["source"] and h["dst"] == a["actor"]
                if a["tag"] == "Basic":
                    c["ordinary"] += 1
                    c["ordinary_damage"] += a["debit"]
                    c["airborne"] += int(h["clip"] == "JumpAttack")
                    if h.get("crit"):
                        c["crit"] += 1
                elif a["tag"] == "Skill":
                    c["skill"] += 1
                    c["skill_damage"] += a["debit"]
                elif a["tag"] == "Item":
                    c["bonus"] += 1
                    c["bonus_damage"] += a["debit"]
                    if h["key"] == "Additional" and abs(h["baseValue"] - 7) < 0.001:
                        c["add7"] += 1
                        c["add7_damage"] += a["debit"]
                    if h["key"] == "Melee" and abs(h["baseValue"] - 36) < 0.001:
                        c["item36"] += 1
                elif a["tag"] == "Status":
                    c["debuff"] += 1
                    c["debuff_damage"] += a["debit"]
    assert count == v["frames"]
    out = []
    for (scene, items), c in record.items():
        out.append(
            dict(
                n=job["n"],
                index=job["i"],
                seed=job["seed"],
                room=scene,
                kind=modes.get(scene),
                bag=items,
                **{
                    k: c[k]
                    for k in (
                        "ordinary",
                        "ordinary_damage",
                        "airborne",
                        "crit",
                        "skill",
                        "skill_damage",
                        "bonus",
                        "bonus_damage",
                        "add7",
                        "add7_damage",
                        "item36",
                        "debuff",
                        "debuff_damage",
                    )
                },
            )
        )
    return out


def main(tag):
    folder = LOG / "market" / tag
    folder.mkdir(exist_ok=False, parents=True)
    data = read(LOG / "cast/cast02/summary.json")
    roles = read(LOG / "cast/cast02/plan.json")["roles"]
    jobs = [r for r in data if r["n"].startswith("n") and r["fold"] in roles["train"]]
    for n in ("n12d", "n12e", "n12f"):
        for v in runs(n):
            if v["status"] == "technical":
                continue
            if v["seed"] not in set(r["seed"] for r in jobs):
                continue
            jobs.append(
                dict(
                    source=(batch(n) / v["file"]).relative_to(ROOT).as_posix(),
                    n=n,
                    i=v["id"],
                    seed=v["seed"],
                    sha=v["sha256"],
                )
            )
    seal(
        folder / "plan.json",
        dict(
            episodes=jobs,
            code=sha(Path(__file__)),
            roles=roles,
            objective="Count basic hits, item receipts with base value 7 and group by observed item sets. Not causal effect estimation or future performance.",
        ),
    )
    rows = []
    for job in jobs:
        episode = measure(job)
        seal(folder / f"{job['n']}-{job['i']}.json", episode)
        rows += episode
    csvout(folder / "summary.csv", rows)
    overview = []
    for name in sorted({s for r in rows for s in r["bag"]}):
        cases = [r for r in rows if name in r["bag"]]
        info = dict(item=name, blocks=len(cases), seeds=len(set(r["seed"] for r in cases)))
        for k in (
            "ordinary",
            "ordinary_damage",
            "skill",
            "skill_damage",
            "bonus_damage",
            "add7",
            "add7_damage",
            "item36",
            "debuff_damage",
        ):
            info[k] = sum(q[k] for q in cases)
        overview.append(info)
    csvout(folder / "support.csv", overview)
    print("hit blocks", len(rows), "Total", sum(q["ordinary"] for q in rows))
    for name in (
        "JagamonsThorn",
        "DeathShadowSpirit",
        "MagesNecklace",
        "GnomeEarthSpirit",
        "ResentmentStone",
    ):
        for present in (True, False):
            s = [q for q in rows if (name in q["bag"]) == present]
            print(
                name,
                present,
                len(s),
                [
                    round(sum(q[k] for q in s))
                    for k in ("ordinary", "add7", "add7_damage", "bonus_damage", "item36")
                ],
            )


if __name__ == "__main__":
    main(sys.argv[1])
