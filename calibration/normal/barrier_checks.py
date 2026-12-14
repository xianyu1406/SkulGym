"""Negative controls for two specific shield accounting mechanisms."""

from basech import *
from audit import measured_expiry, layered_receipt
from defense_checks import pulse
from copy import deepcopy


def checks(label):
    pulse()
    prior = dict(
        shield=17.0,
        gold=500,
        items=["ElderEntsGratitude", "DeterminationOfKnight"],
        playerId=12,
        room=7,
        essence="Q",
        taken=17,
        hp=100,
    )
    now = prior | dict(
        shield=10.0, taken=25.0, items=["ElderEntsGratitude_2", "DeterminationOfKnight"], hp=99.0
    )
    balance = dict(shield=7.0, loss=1.0)

    def mark(t, sec, before, after, amount, block=False):
        return (
            t,
            sec,
            before,
            after,
            0,
            block,
            amount,
            prior["items"] if t < 99 else now["items"],
            False,
            12,
        )

    events = [
        mark(1, 0.01, 0, 50, 0),
        mark(27, 0.45, 50, 7, 43),
        mark(63, 1.05, 7, 17, 0),
        mark(99, 1.65, 17, 10, 7),
    ]
    ledger = [
        dict(t=1, added=[prior["items"][0]], confirmation=(1,)),
        dict(t=62, added=[prior["items"][1]], confirmation=(62,)),
    ]

    def evaluate(P=prior, S=now, B=balance, E=events, R=ledger, key=0):
        return layered_receipt(P, S, B, [now["items"][0]], [prior["items"][0]], 0, key, E, R)

    assert evaluate()["absorbed"] == 50.0
    assert not evaluate(E=events[:1] + events[2:])
    assert not evaluate(R=ledger[:1])
    assert not evaluate(R=ledger[1:])
    assert not evaluate(B=balance | dict(shield=6))
    assert not evaluate(S=now | dict(taken=20))
    assert not evaluate(S=now | dict(room=8))
    assert not evaluate(S=now | dict(gold=450))
    assert not evaluate(key=2048)
    assert not evaluate(E=[events[0], events[1], mark(63, 1.05, 7, 16, 0), events[3]])
    assert not evaluate(S=now | dict(items=now["items"][::-1]))
    test = [
        mark(30, 5.0, 0, 30, 0),
        mark(54, 8.0, 30, 21, 9),
        mark(900, 65.01, 21, 0, 0),
        mark(1500, 81.0, 0, 30, 0),
        mark(5700, 141.015, 30, 0, 0, True),
    ]
    assert measured_expiry(test, 5600, 5800, 30.0, 0.0)
    fail = 0
    for k, index, value in (
        (4, 4, 1),
        (4, 5, False),
        (4, 8, True),
        (4, 6, 1),
        (4, 9, 14),
        (4, 1, 141.1),
        (2, 1, 66),
        (1, 6, 0),
        (0, 3, 20),
        (3, 2, 8),
        (3, 9, 8),
    ):
        z = [list(e) for e in test]
        z[k][index] = value
        assert not measured_expiry([tuple(q) for q in z], 5600, 5800, 30.0, 0.0)
        fail += 1
    assert not measured_expiry(test[-2:], 5600, 5800, 30.0, 0.0)
    assert not measured_expiry(test, 1300, 5800, 30.0, 0.0)
    out = LOG / "regression" / label
    out.mkdir(exist_ok=False, parents=True)
    seal(
        out / "negative.json",
        dict(layered=10, expiry=fail + 2, source=manifest([Path(__file__), BASE / "audit.py"])),
    )
    print("PASS separate layer and timed expiry controls", 10, fail + 2)


if __name__ == "__main__":
    checks(sys.argv[1])
