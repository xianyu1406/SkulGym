"""Check price sightings against actual purchases before using them in bids.
Network, hidden shop schedules and prices for unseen items are inaccessible.
"""

from basech import *
from collections import Counter, deque
from invoice import shown


def signs(s):
    if not s.get("priceScan") or s.get("priceFault"):
        return []
    costs = s.get("priceAmounts") or ()
    positions = s.get("pricePoints") or ()
    if len(positions) != 3 * len(costs):
        raise ValueError("Price observation lost label alignment")
    return [(int(v), *positions[3 * k : 3 * k + 3]) for k, v in enumerate(costs)]


def review(n, i):
    v = runs(n, False)[i]
    assert v["sha256"] and v["status"] not in ("active", "technical")
    f = batch(n) / v["file"]
    assert v["sha256"] == sha(f)
    history = deque(maxlen=4)
    checks = []
    counts = Counter()
    stable = set()
    last = None
    area = None
    with gzip.open(f, "rb") as stream:
        for line in stream:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            if b'"priceScan":true' not in line and b"CollectorReroll" not in line:
                last = None
                continue
            row = json.loads(line)
            s = row["state"]
            if area != s["room"]:
                history.clear()
                last = None
                area = s["room"]
            labels = signs(s)
            if s.get("priceScan"):
                counts["observations"] += 1
                counts["faults"] += int(s["priceFault"])
                counts["with_label"] += int(bool(labels))
                history.append((s["frame"], labels))
                stable.update(
                    (s["room"], p, round(x, 1), round(y, 1), style) for p, x, y, style in labels
                )
            if last and s["gold"] < last["gold"]:
                cost = last["gold"] - s["gold"]
                offers = list(shown(last))
                witnesses = []
                for stamp, prices in history:
                    if not 1 <= s["frame"] - stamp <= 24:
                        continue
                    for value, x, y, style in prices:
                        for v0 in obj(last):
                            if not v0["popup"] or not v0["interactive"]:
                                continue
                            if abs(v0["x"] - x) > 1.05 or abs(v0["y"] - y) > 3.24:
                                continue
                            witnesses.append(
                                [
                                    stamp,
                                    v0["name"],
                                    value,
                                    round(x - v0["x"], 2),
                                    round(y - v0["y"], 2),
                                    style,
                                ]
                            )
                numbers = {v[2] for v in witnesses}
                verdict = (
                    "matched"
                    if numbers == {cost}
                    else "missing"
                    if not numbers
                    else "ambiguous"
                    if len(numbers) > 1
                    else "different"
                )
                counts[verdict] += 1
                checks.append(
                    dict(
                        t=s["frame"],
                        room=area,
                        offer=offers,
                        observed_cost=cost,
                        nearby=witnesses,
                        status=verdict,
                    )
                )
            last = s
    return dict(
        batch=n, i=i, raw=sha(f), signals=counts, payments=checks, distinct_labels=sorted(stable)
    )


if __name__ == "__main__":
    dest = LOG / "market" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(dest / "source.json", manifest([BASE / "posted_prices.py", BASE / "VisibleStock.cs"]))
    for case in sys.argv[2:]:
        n, i = case.split("/")
        facts = review(n, int(i))
        seal(dest / (n + "-" + i + ".json"), facts)
        print(n, i, dict(facts["signals"]))
