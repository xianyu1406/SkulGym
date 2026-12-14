"""Validate prices before actual payment. Calibration data are never
read by live valuation. Price delta for a paid refresh resets the shelf."""

from basech import *
from shelf_price import ShelfPrices
from swap_proof import SwapProof
from invoice import changes, shown
from independent import button
from journey import view
from control_replay import hide


def check_case(n, i):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert v["status"] not in ("active", "technical") and sha(f) == v["sha256"]
    price = ShelfPrices()
    previous = None
    stamp = None
    records = []
    modal = SwapProof()
    debits = {}
    with gzip.open(f, "rb") as fp:
        for line in fp:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            if b"CollectorReroll/" not in line:
                previous = None
                continue
            e = json.loads(line)
            s = e["state"]
            t = s["frame"]
            if stamp != s["room"]:
                price = ShelfPrices()
                previous = None
                stamp = s["room"]
                modal = SwapProof()
            if previous:
                debit = previous["gold"] - s["gold"]
                if debit > 0:
                    debits[t] = dict(
                        t=t,
                        amount=debit,
                        added=changes(previous, s)[0],
                        removed=changes(previous, s)[1],
                    )
                modal.tick(t, previous, s, button(e["key"]))
                if previous["items"] != s["items"]:
                    plus, minus, cost = changes(previous, s)
                    confirmed = modal.confirm(t, previous, s, plus, minus, cost)
                    if confirmed:
                        pending = [
                            r
                            for r in records
                            if r["t"] == confirmed["popup"]
                            and r["name"].split("/")[1] == confirmed["offered"]
                            and not r["changed"]
                        ]
                        if len(pending) == 1 and cost > 0:
                            row = pending[0]
                            sign = row["sign"]
                            row.update(
                                changed=cost,
                                binding=confirmed,
                                paid_at=t,
                                verdict="no_confirmed_price"
                                if not sign
                                else "matched"
                                if sign["price"] == cost
                                else "different",
                            )
            if previous and e["key"] == 98 and s["pressed"] & 2048:
                posts = [
                    q for q in obj(previous) if q["popup"] and q["interactive"] and q["active"]
                ]
                if (
                    not posts
                    and previous["gold"] > s["gold"]
                    and s["held"] == 2048
                    and previous["playerId"] == s["playerId"]
                ):
                    receipt = shown(previous)
                    if len(receipt) == 1 and receipt[0][1] == "meal" and s["hp"] > previous["hp"]:
                        posts = [
                            q
                            for q in obj(previous)
                            if q["active"]
                            and q["interactive"]
                            and q["category"] == "AbilityBuffDisplay"
                            and q["name"].split("/")[1] == receipt[0][0]
                        ]
                if len(posts) == 1:
                    match = price.match(posts[0], t - 1)
                    paid = previous["gold"] - s["gold"]
                    proof = bool(paid > 0 and match and match["price"] == paid)
                    records.append(
                        dict(
                            t=t,
                            name=posts[0]["name"],
                            sign=match,
                            changed=paid,
                            verdict="matched"
                            if proof
                            else "different"
                            if paid > 0 and match
                            else "no_confirmed_price"
                            if paid > 0
                            else "no_immediate_debit",
                        )
                    )
                    if paid and posts[0]["category"] == "CollectorReroll":
                        price.forget(t)
            price.update(view(hide(s)), t)
            previous = s
    bound = {r.get("paid_at", r["t"]): r for r in records if r["changed"] > 0}
    pending = [row for t, row in debits.items() if not t in bound]
    assert all(k in debits and debits[k]["amount"] == r["changed"] for k, r in bound.items())
    return dict(
        n=n,
        i=i,
        sha=v["sha256"],
        payments=records,
        total_debits=sum(v["amount"] for v in debits.values()),
        unmatched_debits=pending,
        assigned=sum(q["changed"] for q in bound.values()),
    )


if __name__ == "__main__":
    folder = LOG / "market" / sys.argv[1]
    folder.mkdir(parents=True, exist_ok=False)
    seal(
        folder / "manifest.json",
        manifest(
            [
                BASE / "shelf_price.py",
                BASE / "check_prices.py",
                BASE / "VisibleStock.cs",
                BASE / "swap_proof.py",
                BASE / "invoice.py",
                BASE / "independent.py",
            ]
        ),
    )
    for part in sys.argv[2:]:
        n, i = part.split("/")
        data = check_case(n, int(i))
        seal(folder / (n + "-" + i + ".json"), data)
        print(
            n,
            i,
            [
                (
                    q["name"].split("/")[1],
                    q["changed"],
                    (q["sign"] or {}).get("price"),
                    q["verdict"],
                )
                for q in data["payments"]
                if q["changed"] > 0 or q["sign"]
            ],
        )
