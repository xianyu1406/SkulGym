"""Compare utility scores with the same causal inventory and offers.
Reported alternative bids do not stand in for actual purchases.
"""

from basech import *
from journey import view
from control_replay import hide
from loadout import Build
from valuation import tag, safe_offer
from shelf_price import ShelfPrices
from progress55 import available
from types import SimpleNamespace as T


def evaluate(key, dest, catalogue):
    n, i = key.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert sha(f) == v["sha256"] and v["status"] not in ("technical", "active")
    models = [Build(True, catalogue, x) for x in (False, True)]
    outcomes = []
    prev = None
    prices = ShelfPrices()
    checked = set()
    with gzip.open(f, "rb") as stream:
        for line in stream:
            if line.startswith(b'{"kind":"spawn"'):
                prev = view(hide(json.loads(line)["state"]))
                continue
            if line.startswith(b'{"kind":"frame"'):
                e = json.loads(line)
                current = hide(e["state"])
                s = view(current)
                t = s["frame"]
                if e["transition"]:
                    prices = ShelfPrices()
                else:
                    prices.update(s, t)
                    for model in models:
                        model.update(s, e)
                        model.observe_sale(prev, s)
                        if current.get("offerPopup"):
                            model.cards.observe(current, t)
                prev = s
                continue
            if not line.startswith(b'{"kind":"decision"') or not (
                b'"task":"spoils"' in line
                or b"CollectorReroll" in line
                or prev
                and any("CollectorReroll/" in o for o in prev["objectNames"])
            ):
                continue
            d = json.loads(line)
            s = prev
            t = d["t"]
            all_objects = list(obj(s))
            market = any(o["category"] == "CollectorReroll" for o in all_objects)
            if not market and not (d["task"] == "spoils" and d["code"] == 98):
                continue
            pool = [
                q
                for q in all_objects
                if q["category"] == "DroppedGear"
                and available(q)
                and models[0].verified_item(tag(q))
            ]
            if not pool:
                continue
            if market:
                pool = [q for q in pool if q["popup"] and prices.match(q, t)]
            if not pool:
                continue
            observed = sorted(tag(p) for p in pool)
            token = (market, tuple(observed), tuple(s["items"]))
            if token in checked:
                continue
            checked.add(token)
            prices_now = {tag(q): prices.match(q, t)["price"] if market else 0 for q in pool}
            keep = []
            for model in models:
                book = T(build=model, checkout=T(refused=set()))
                bids = []
                for offer in pool:
                    name = tag(offer)
                    price = prices_now[name]
                    value = model.offer(name, s, price)
                    if market and len(s["items"]) == 9:
                        ok = safe_offer(offer | dict(posted=dict(price=price)), s, book)
                    else:
                        ok = s["gold"] >= price and (len(s["items"]) < 9 or value["gain"] > 5)
                    bids.append(
                        dict(value=value, item=name, available=ok, distance=abs(offer["dx"]))
                    )
                top = max(
                    (b for b in bids if b["available"]),
                    key=lambda u: u["value"]["gain"] - 0.1 * u["distance"],
                    default=None,
                )
                keep.append(dict(best=top and top["item"], offers=bids))
            outcomes.append(
                dict(
                    t=t,
                    market=market,
                    hp=s["hp"],
                    maximum=s["maxHp"],
                    bag=s["items"],
                    gold=s["gold"],
                    prices=prices_now,
                    actual=tag(d["object"]) if d.get("object") and d["code"] == 98 else "",
                    prior=keep[0],
                    measured=keep[1],
                )
            )
    changed = [
        (q["t"], q["prior"]["best"], q["measured"]["best"])
        for q in outcomes
        if q["prior"]["best"] != q["measured"]["best"]
    ]
    seal(
        dest / (key.replace("/", "-") + ".json"),
        dict(source=v["sha256"], measurements=outcomes, changed=changed),
    )
    print(key, len(outcomes), changed, flush=True)


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    label = sys.argv[2]
    seal(
        dest / "source.json",
        manifest(
            [
                Path(__file__),
                BASE / "loadout.py",
                BASE / "valuation.py",
                CONF / "effect01.json",
                CONF / (label + ".json"),
            ]
        ),
    )
    for src in sys.argv[3:]:
        evaluate(src, dest, label)
