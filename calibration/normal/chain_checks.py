"""Trace isolation, corruption checks and balance conservation for real cases."""

from basech import *
from copy import deepcopy
from settlement import Credits
from reconcile import Accounting
from swap_proof import SwapProof
from independent import button
from invoice import changes
from audit import proportional_reset
from cap_receipt import split
from arena_lab import read_zone


def window(i, start, end):
    v = runs("n13e")[i]
    path = batch("n13e") / v["file"]
    assert sha(path) == v["sha256"]
    return [
        (step, s, e)
        for step, s, d, e in read_zone(path, dict(start=start - 4, end=end))
        if step >= start
    ]


def run(tag):
    records = window(0, 96294, 96300)

    def classify(records):
        c = Credits()
        independent = Accounting()
        for step, s, e in records:
            now = e["state"]
            live = dict(deaths=[], unverified=[])
            c.update(s, now, live, step)
            data, dead, flags = independent.step(s, now, step, button(e["key"]))

        def total(book, key):
            return sum(
                q[key]
                for q in book
                if (q.get("kind") or q.get("origin")) in ("linked_status", "Quintessence")
            )

        return total(live.get("outgoing", []), "debit"), total(data, "damage")

    assert classify(records) == (105.0, 105.0)
    negatives = []

    def bad(key, change):
        z = deepcopy(records)
        change(z)
        low, high = classify(z)
        assert low < 105 and high < 105, (key, low, high)
        negatives.append(key)

    bad("no_activation", lambda z: z[3][2]["state"].update(held=0))
    bad("no_live_shot", lambda z: z[-1][1].update(orbs=[]))
    for k, v in [
        ("move", 33),
        ("unity", 8),
        ("src", 44),
        ("dst", 99),
        ("shot", 55),
        ("kind", "another"),
        ("key", "no"),
        ("tag", "Item"),
        ("hp", 25),
        ("id", 900000),
    ]:
        bad(k, lambda z: z[-1][2]["state"]["events"][3].update({k: v}))
    bad("amount", lambda z: z[-1][2]["state"]["events"][-2].update(amount=2.0))
    bad("after", lambda z: z[-1][2]["state"]["events"].pop())
    old = window(1, 86067, 86113)

    def purchase(seq):
        p = SwapProof()
        for step, s, e in seq:
            now = e["state"]
            p.tick(step, s, now, button(e["key"]))
        return p.confirm(step, s, now, *changes(s, now))

    verified = purchase(old)
    assert verified and verified["opening_credit"]["amount"] == 6 and not verified["cost"]
    for v in ("input", "reward", "wrong_item", "passive", "shop", "cost"):
        test = deepcopy(old)
        a = test[1][2]["state"]
        if v == "input":
            a["pressed"] = 2
        if v == "reward":
            test[1][1]["objectNames"] = []
        if v == "wrong_item":
            test[-1][2]["state"]["items"][6] = "Unknown"
        if v == "passive":
            a["blocked"] = False
        if v == "shop":
            test[1][1]["objectNames"].append("CollectorReroll/Seller/Button")
        if v == "cost":
            test[-1][2]["state"]["gold"] -= 10
        assert not purchase(test), v
        negatives.append(v)
    step, b, e = window(1, 107387, 107387)[0]
    final = e["state"]
    assert proportional_reset(b, final) and split(b, final, deepcopy(e), step, step - 1) == 8.0
    for k, v in (
        ("hp", 71),
        ("maxHp", 156),
        ("held", 4096),
        ("pressed", 4096),
        ("room", 0),
        ("taken", 841.0),
        ("playerId", 4),
        ("events", [{}]),
        ("items", []),
        ("blocked", True),
        ("gold", 5),
    ):
        alt = final | {k: v}
        assert not proportional_reset(b, alt)
        assert split(b, alt, deepcopy(e), step, step - 1) == 0, k
        negatives.append("capacity_" + k)
    assert not split(b, final, deepcopy(e), step, step - 2)
    assert e["loss"] == 8 and e["ledger"]["damage"] == 8.0
    folder = LOG / "regression" / tag
    folder.mkdir(exist_ok=False, parents=True)
    seal(
        folder / "checks.json",
        dict(
            implementation=manifest(
                [
                    Path(__file__),
                    *[
                        BASE / q
                        for q in (
                            "audit.py",
                            "settlement.py",
                            "reconcile.py",
                            "swap_proof.py",
                            "cap_receipt.py",
                        )
                    ],
                ]
            ),
            trials=[v["sha256"] for v in runs("n13e")],
            link_total=105,
            capital=verified,
            cap_debit=8,
            corrupt=negatives,
        ),
    )
    print("PASS", len(negatives), "negative mutations", verified, flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
