"""Blind to future stock; save evidence and a sanitized catalog of verified
equipment only. Unknown heads, essence and non-item popups are not admitted."""

from basech import *
from collections import Counter, defaultdict
from offer_readout import Catalogue, parse


def gather(label, arms):
    folder = LOG / "market" / label
    folder.mkdir(parents=True, exist_ok=False)
    facts = defaultdict(list)
    acquired = set(read(CONF / "item-catalogue.json")["items"])
    origins = {}
    for spec in arms:
        n, i = spec.split("/")
        v = runs(n, False)[int(i)]
        file = batch(n) / v["file"]
        assert v["sha256"] == sha(file) and v["status"] not in ("technical", "active")
        book = Catalogue()
        levels = Counter()
        observed = set()
        active = set()
        source = []
        with gzip.open(file, "rb") as f:
            for l in f:
                if b'"offerPopup":"DroppedGear/' not in l or not l.startswith(b'{"kind":"frame"'):
                    continue
                s = json.loads(l)["state"]
                t = s["frame"]
                observed.update(s["items"])
                if s.get("offerTextFault"):
                    levels["fault"] += 1
                levels["sample"] += 1
                p = parse(s)
                if not p:
                    continue
                levels["accepted"] += 1
                name, data, cost = p
                book.observe(s, t)
                active.add(name)
                if name not in book.items:
                    continue
                stock = [
                    o
                    for o in obj(s)
                    if o["active"] and o["interactive"] and o["category"] == "DroppedGear"
                ]
                match = next((o for o in stock if o["name"] == s["offerPopup"]), None)
                if match is None:
                    continue
                rack = (
                    any(o["category"] == "CollectorReroll" for o in obj(s))
                    and sum(
                        abs(o["y"] - match["y"]) < 0.18 and abs(o["x"] - match["x"]) < 8.4
                        for o in stock
                    )
                    >= 3
                )
                source.append(
                    dict(
                        at=t,
                        name=name,
                        stock=bool(rack),
                        amount=cost,
                        description=sha_text(s["offerText"]),
                        features=data,
                    )
                )
        acquired.update(observed)
        origins[spec] = v["sha256"]
        for name, datum in book.items.items():
            sources = [x for x in source if x["name"] == name]
            facts[name].append(
                dict(
                    source=spec,
                    datum=datum,
                    stock=any(x["stock"] for x in sources),
                    confirmations=book.confirmations[name],
                )
            )
        seal(
            folder / (spec.replace("/", "-") + ".json"),
            dict(
                samples=levels, items=book.items, uncertain=sorted(book.uncertain), evidence=source
            ),
        )
    released = {}
    for name, sightings in facts.items():
        if name not in acquired and not any(q["stock"] for q in sightings):
            continue
        signatures = {typed(s["datum"]["groups"]) for s in sightings}
        if len(signatures) != 1:
            continue
        items = [s["datum"] for s in sightings]
        keep = max(items, key=lambda q: len(q["stats"]))
        if any(not s["stats"].items() <= keep["stats"].items() for s in items):
            continue
        released[name] = keep
    seal(
        folder / "sources.json",
        dict(
            source=origins, values=facts, code=manifest([Path(__file__), BASE / "offer_readout.py"])
        ),
    )
    seal(
        folder / "catalog.json",
        dict(
            items=released,
            note="At least two matching observations on a visible offer. Requires independently observed inventory or a current shop shelf. No grade data.",
            evidence=sha(folder / "sources.json"),
        ),
    )
    print(label, len(facts), "parsed", len(released), "retained", sorted(released), flush=True)


def sha_text(text):
    return hashlib.sha256(typed(text).encode("utf8")).hexdigest()


if __name__ == "__main__":
    gather(sys.argv[1], sys.argv[2:])
