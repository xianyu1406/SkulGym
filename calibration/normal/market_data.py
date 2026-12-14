"""Read earlier, completed reports to fit a shop decision model.
Only current stock and real receipts. No data from an open confirmation batch."""

from basech import *
from valuation import tag, SETS
from progress55 import available
from collections import Counter
from statistics import median


def rack(s):
    stock = [o for o in obj(s) if o["category"] == "DroppedGear" and available(o)]
    row = [
        o
        for o in stock
        if sum(abs(q["y"] - o["y"]) < 0.18 and abs(q["x"] - o["x"]) < 8.4 for q in stock) >= 3
    ]
    return [tag(o) for o in sorted(row, key=lambda z: z["x"])]


def examine(f, t):
    rooms = t.get("regions", [])
    sales = {r["at"]: r for r in t.get("purchases", [])}
    boards = []
    offers = []
    damage = []
    step = 0
    last = None
    menu = 0
    hits = []
    gains = []
    masks = Counter()
    for z in rooms:
        if not z["entry"]:
            continue
        inv = z["entry"]
        if z["combat"] and z["kind"] not in ("boss", "mid") and z.get("exit"):
            damage.append(
                dict(
                    t=z["start"],
                    ticks=z["duration"],
                    chapter=z["chapter"],
                    start=inv["hp"],
                    cap=inv["cap"],
                    loss=z["loss"],
                    healing=z["heal"],
                    shield=z["shield"],
                    output=z["output"],
                    armor=int("BasicCarleonArmor" in inv["items"]),
                    revenge=len(set(inv["items"]) & SETS["revenge"][0]),
                    items=len(inv["items"]),
                    gear=" ".join(inv["items"]),
                )
            )
    if not any(v["kind"] == "shop" for v in rooms):
        return boards, offers, damage
    with gzip.open(f, "rb") as data:
        for line in data:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            step += 1
            if not (b'"CollectorReroll/' in line or step - 1 in sales or step in sales):
                continue
            record = json.loads(line)
            s = record["state"]
            if not any(v.startswith("CollectorReroll/") for v in s["objectNames"]):
                continue
            if s["blocked"] or s["dialogue"]:
                continue
            items = rack(s)
            if not last or last[0] != s["room"]:
                last = (s["room"], [])
                menu += 1
            if len(items) == 4 and items != last[1]:
                boards.append(
                    dict(
                        t=step,
                        room=s["room"],
                        chapter=s["chapter"],
                        sequence=menu,
                        roll=int(bool(last[1])),
                        stock=items,
                        bag=s["items"],
                        gold=s["gold"],
                        hp=s["hp"],
                        cap=s["maxHp"],
                    )
                )
                last = (s["room"], items)
            if step - 1 in sales:
                rec = sales[step - 1]
                before = rec["pre"]
                if rec["kind"] not in ("item", "food", "refresh"):
                    continue
                offers.append(
                    dict(
                        t=step,
                        kind=rec["kind"],
                        label=rec["component"].split("/")[1],
                        sequence=menu,
                        offered=before["gold"],
                        paid=before["gold"] - s["gold"],
                        added=" ".join(v for v in s["items"] if v not in before["items"]),
                        gain=s["hp"] - before["hp"],
                        hp=before["hp"],
                        cap=before["cap"],
                        chapter=s["chapter"],
                    )
                )
    return boards, offers, damage


def gather(dest, known, extra):
    folder = LOG / "market" / dest
    folder.mkdir(exist_ok=False, parents=True)
    sessions = [(ROOT / "reports-ch1", name) for name in known] + [(LOG, n) for n in extra]
    b = []
    r = []
    d = []
    manifest0 = {}
    for root, n in sessions:
        p = root / "runs" / n / "session.json"
        q = read(p)
        check(q)
        manifest0[n] = sha(p)
        for t in q["trials"]:
            if t["status"] == "technical":
                continue
            f = p.parent / t["file"]
            assert sha(f) == t["sha256"]
            scopes = examine(f, t)
            # Assign at the original seed level; repeated trials cannot leak across cohorts.
            split = (
                int(hashlib.sha256(("shelf-v1-" + str(t["seed"])).encode()).hexdigest()[:6], 16) % 5
            )
            header = dict(batch=n, id=t["id"], seed=t["seed"], fold=split)
            for dest, part in zip((b, r, d), scopes, strict=True):
                dest.extend(header | v for v in part)
        print(n, len(b), len(r), len(d), flush=True)
    seal(folder / "data.json", dict(boards=b, prices=r, encounters=d))
    csvout(folder / "changes.csv", r)
    csvout(folder / "intervals.csv", d)
    seal(
        folder / "record.json",
        dict(
            disjoint_by="seed",
            files=manifest0,
            code=sha(Path(__file__)),
            output=sha(folder / "data.json"),
        ),
    )


if __name__ == "__main__":
    gather(
        sys.argv[1], ["chap%02d" % j for j in range(3, 18)] + ["final01", "final02"], sys.argv[2:]
    )
