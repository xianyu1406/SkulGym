"""Closed-cohort chapter table. This file is offline only. All assigned starts count.
A progress comparison ends at the same entered room; no inferred damage after death.
"""

from basech import *
from impact_view import revised, Archive


def resolve(names=None):
    if names:
        return list(names)
    result = []
    for p in ORDER.glob("*.json"):
        q = read(p)
        if q["kind"] not in ("chapter-dev", "boss-dev", "chapter-eval"):
            continue
        result.append((q["time"], p.stem))
    return [n for _, n in sorted(result)]


def missing(name):
    return not (LOG / "results" / name / "chapter-proof.json").exists()


def assets(q, r, e):
    name = q["name"]
    rooms = e.get("rooms", [])
    fields = dict(batch=name, scope=q["kind"], id=e["id"], seed=r["seed"])
    deals = []
    for x in r.get("purchases", []):
        a, b = x["pre"], x["post"]
        deals.append(
            fields
            | dict(
                t=x["at"],
                kind=x["kind"],
                component=x["component"],
                confirmed=x["confirmed"],
                paid=a["gold"] - b["gold"],
                hp=b["hp"] - a["hp"],
                cap=b["cap"] - a["cap"],
                shield=b["shield"] - a["shield"],
                bag=" | ".join(b["items"]),
            )
        )
    sheets = []
    for i, o in enumerate(rooms):
        kind = (
            "control"
            if o["chapter"] != "Chapter1"
            else "boss"
            if o["boss"]
            else "mid"
            if o["mid"]
            else "battle"
            if o["active"]
            else "shop"
            if o["shop"] or set(o.get("visible", ())) & {"AbilityBuffDisplay", "CollectorReroll"}
            else "other"
        )
        sheets.append(
            fields
            | dict(
                index=i + 1,
                kind=kind,
                room=o["map"],
                chapter=o["chapter"],
                start=o["start"],
                last=o["end"],
                done=o["confirmed"],
                hp=o["start_hp"],
                end_hp=o["end_hp"],
                loss=o["took"],
                gain=o["healed"],
                shield=o["shield"],
                overflow=o["overflow"],
                attributed=o["hits"],
                kills=o["killed"],
                gold=o["gold"],
                end_gold=o["final_gold"],
                items=" | ".join(o["entry_items"]),
                after_items=" | ".join(o["final_items"]),
            )
        )
    shops = [z for z in sheets if z["kind"] == "shop"]

    def reached(i):
        return int(any(z["kind"] == i for z in sheets))

    mid = next((z for z in sheets if z["kind"] == "mid"), None)
    encounters = [z for z in sheets if z["kind"] == "battle"]
    actual = [z for z in sheets if z["chapter"] == "Chapter1"]
    passed = [z for z in encounters if z["done"]]
    last = actual[-1] if actual else {}
    # Door crossings and effective combat rooms have different denominators.
    meta = fields | dict(
        repeated=q.get("development_recheck", ""),
        status=e["status"],
        frames=e.get("frames", r.get("frames")),
        full=int(e["full"]),
        died=int(r["status"] == "dead"),
        technical=int(r["status"] == "technical"),
        warnings=len(e.get("issues", [])),
        battles=len(encounters),
        battle_cleared=len(passed),
        reached_first_shop=int(bool(shops)),
        reached_second_shop=int(len(shops) > 1),
        shop1_hp=shops[0]["hp"] if shops else None,
        shop2_hp=shops[1]["hp"] if len(shops) > 1 else None,
        mid=reached("mid"),
        mid_clear=int(e.get("mid_clear", False)),
        mid_loss=mid["loss"] if mid else None,
        mid_exit_hp=mid["end_hp"] if mid and e.get("mid_clear") else None,
        first_loss=encounters[0]["loss"] if encounters else None,
        first_hp=encounters[0]["end_hp"] if encounters and encounters[0]["done"] else 0,
        boss=int(e["boss"]),
        kill=int(e["kill"]),
        boss_damage=e.get("damage_to_boss", 0),
        response=e.get("response"),
        loss=e.get("loss"),
        gain=e.get("heal"),
        shield=e.get("shield"),
        overflow=e.get("overkill"),
        cap_linked=e.get("cap_gain"),
        residual=e.get("unresolved"),
        hp=e.get("hp"),
        bought=sum(1 for k in deals if k["paid"] > 0 and k["kind"] == "item"),
        food_events=sum(1 for k in deals if k["paid"] > 0 and k["kind"] == "food"),
        food_net_gain=sum(k["hp"] for k in deals if k["paid"] > 0 and k["kind"] == "food"),
        farthest=last.get("index"),
        last_kind=last.get("kind"),
        last_room=last.get("room"),
        route=" > ".join(e.get("route", [])),
        evidence=r.get("file"),
        sha=r.get("sha256"),
    )
    return meta, sheets, deals


def aggregate(records, title):
    sums = lambda key: sum(x[key] or 0 for x in records)
    count = len(records)
    return dict(
        batch=title,
        n=count,
        seeds=len(set(k["seed"] for k in records)),
        technical=sums("technical"),
        cleared=sums("battle_cleared"),
        first_hp_zero=round(sums("first_hp") / count, 2),
        mid=sums("mid"),
        mid_clear=sums("mid_clear"),
        second_shop=sums("reached_second_shop"),
        boss=sums("boss"),
        kill=sums("kill"),
        full=sums("full"),
        dead=sums("died"),
        timeouts=sum("timeout" in k["status"] for k in records),
        loss=sums("loss"),
        gain=sums("gain"),
        shield=sums("shield"),
        food=sums("food_events"),
        items=sums("bought"),
    )


def assemble(names):
    details = []
    deals = []
    sheets = []
    groups = []
    sources = {}
    for n in names:
        meta = read(lockfile(n))
        directory = LOG / "results" / n
        proof = read(directory / "chapter-proof.json")
        assert proof["registry"] == sha(lockfile(n))
        trials = revised(Archive(ROOT), n)
        extra = LOG / "outgoing" / n / "corrections.json"
        if extra.is_file():
            sources.update(manifest([extra]))
        source = runs(n)
        assert proof["total"] == len(meta["plan"]) == len(trials) == len(source)
        records = []
        for i, (e, r) in enumerate(zip(trials, source, strict=True)):
            assert i == e["id"] == r["id"] and e["seed"] == r["seed"] == meta["plan"][i]["seed"]
            z, x, y = assets(meta, r, e)
            records.append(z)
            sheets += x
            deals += y
        assert sum(k["full"] for k in records) == proof["full"]
        details += records
        groups.append(aggregate(records, n))
        sources.update(
            manifest(
                [
                    batch(n) / "session.json",
                    directory / "chapter-proof.json",
                    directory / "steps.json",
                    lockfile(n),
                ]
            )
        )
    matches = []
    for t in details:
        if not t["repeated"]:
            continue
        a = next(
            (p for p in details if p["batch"] == t["repeated"] and p["seed"] == t["seed"]), None
        )
        if not a:
            continue
        assert t["scope"] == "chapter-dev" and a["scope"] in ("chapter-dev", "chapter-eval")
        base = {q["index"]: q for q in sheets if q["batch"] == a["batch"] and q["id"] == a["id"]}
        other = {q["index"]: q for q in sheets if q["batch"] == t["batch"] and q["id"] == t["id"]}
        same = 0
        cleared = 0
        loss1 = loss2 = gain1 = gain2 = 0
        for idx in sorted(set(base) & set(other)):
            r, s = base[idx], other[idx]
            if r["room"] != s["room"] or r["kind"] != s["kind"]:
                break
            same += 1
            if not r["done"] or not s["done"]:
                break
            cleared += 1
            loss1 += r["loss"]
            loss2 += s["loss"]
            gain1 += r["gain"]
            gain2 += s["gain"]
        matches.append(
            dict(
                reference=a["batch"],
                batch=t["batch"],
                id=t["id"],
                seed=t["seed"],
                before=a["status"],
                after=t["status"],
                reached_a=a["battle_cleared"],
                reached_b=t["battle_cleared"],
                prefix_entered=same,
                prefix_confirmed=cleared,
                prefix_loss_a=loss1,
                prefix_loss_b=loss2,
                prefix_gain_a=gain1,
                prefix_gain_b=gain2,
                first_exit_a=a["first_hp"],
                first_exit_b=t["first_hp"],
            )
        )
    return dict(starts=details, rooms=sheets, offers=deals, panels=groups, matched=matches), sources


def emit(tag, names=None):
    out = LOG / "cohorts" / tag
    assert not out.exists()
    names = resolve(names)
    data, sources = assemble(names)
    out.mkdir(parents=True)
    for label, rows in data.items():
        if rows:
            csvout(out / (label + ".csv"), rows)
    seal(
        out / "roster.json",
        dict(names=names, sources=sources, code=sha(Path(__file__)), n=len(data["starts"])),
    )
    print(
        len(data["starts"]),
        "assigned",
        len(data["matched"]),
        "paired retries",
        len(data["rooms"]),
        "observed visits",
    )
    for q in data["panels"][-6:]:
        print(q)


if __name__ == "__main__":
    emit(sys.argv[1], sys.argv[2:])
