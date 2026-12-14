"""Offline intervention tests. Decisions are queried against observed states,
never used to claim savings. The policy receives only the redacted projection.
"""

from basech import *
from audit import barrier_receipt
from salvo import Volley
from ripples import Ripples
from journey import view, observed
from duel import Duel
from copy import deepcopy
from control_replay import hide
from collections import Counter, deque
from chapter import guard
from types import SimpleNamespace


def slices(n, i, windows):
    q = runs(n)[i]
    f = batch(n) / q["file"]
    assert sha(f) == q["sha256"]
    with gzip.open(f, "rb") as g:
        t = 0
        s = None
        for line in g:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if t > windows[-1][1]:
                break
            if not any(l <= t <= r for l, r in windows):
                continue
            e = json.loads(line)
            s = view(hide(e["state"]))
            yield t, s, observed(s), e


def pulse():
    def make(k, action=0, combat=False):
        return (k * 100, k * 60.0167, 0.0, 10.0, action, True, 0.0, ("unchanged",), combat, 33)

    seq = [make(k) for k in range(1, 5)]
    assert barrier_receipt(seq, 280, 315, 0.0, 10.0)["retrospective"]
    assert not barrier_receipt(seq, 380, 415, 0.0, 10.0)["retrospective"]
    assert not barrier_receipt(seq[:3], 280, 315, 0.0, 10.0)
    for r in [make(3, 32), make(3, 0, True), make(7)]:
        assert not barrier_receipt([*seq[:2], r, seq[-1]], 280, 315, 0.0, 10.0)
    assert not barrier_receipt(seq, 280, 315, 0.0, 20.0)
    assert not barrier_receipt(seq, 280, 415, 0.0, 10.0)
    missed = [make(k) for k in (1, 2, 4, 5, 6, 7)]
    shift = barrier_receipt(missed, 480, 515, 0.0, 10.0)
    assert shift["anchors"] == [400, 500, 600, 700] and shift["retrospective"]
    assert not barrier_receipt(missed[:-1], 480, 515, 0.0, 10.0)
    for changed in [
        make(5, 1),
        make(5, 0, True),
        make(5)[:-1] + (90,),
        make(5)[:7] + (("other",), False, 33),
        make(5)[:1] + (302,) + make(5)[2:],
    ]:
        assert not barrier_receipt(missed[:3] + [changed] + missed[4:], 480, 515, 0.0, 10.0)
    print("barrier receipt controls passed")


def archer(n, i, period):
    a = Volley()
    snaps = []
    releases = []
    signals = deque(maxlen=24)
    attempts = Counter()
    for t, s, b, row in slices(n, i, [period]):
        a.observe(s, t)
        assert not set(b) & {"seed", "route", "map", "room", "hiddenDoor", "path"}
        if t % 4 == 1:
            x = b["footX"]
            prev = None
            if a.arc:
                prev = a.arc["side"]
            log = {}
            order = a.evade(b, t, log, []) or (1 if b["vx"] < 0 else 2, "test_walk", 0, False)
            result = a.snares(b, t, log, order)
            guard(result[0])
            attempts[result[1]] += 1
            if "snare" in log:
                signals.append([t, result[1], log["snare"]["since"], log["snare"]["dx"]])
            if prev and (not releases or t - releases[-1][0] > 225):
                releases.append(
                    [t, prev, round(x, 2), round(b["rays"][8], 2), round(b["rays"][0], 2)]
                )
        for v in row["ledger"]["contacts"]:
            if (
                v["channel"] == "Melee"
                and v["damage"] == 6
                and v["uid"] in [q["uid"] for q in entities(s) if q["maxhp"] == 2975]
            ):
                snaps.append([t, [q for q in signals if 1 <= t - q[0] <= 24]])
    print(
        n,
        i,
        "visible early snare warnings",
        sum(bool(v) for t, v in snaps),
        "/",
        len(snaps),
        "volley exits",
        releases,
    )
    return dict(early=snaps, turn=releases, actions=attempts)


def surge():
    r = Ripples()
    early = deque(maxlen=30)
    cases = []
    for t, s, b, e in slices("n12", 0, [(70000, 73720)]):
        r.observe(b, t)
        q = r.danger(b, t)
        if q and t % 4 == 0:
            early.append([t, round(q[0], 2), q[1]["p"]])
        for h in e["ledger"]["contacts"]:
            if h["damage"] and h["channel"] == "Projectile" and h["uid"] not in b["enemyIds"]:
                cases.append([t, h["damage"], [v for v in early if 1 <= t - v[0] <= 16]])
    print("swept front indications", sum(bool(v) for _, _, v in cases), "/", len(cases))
    return cases


def duel():
    a = Duel(True, True)
    signals = []
    taps = Counter()
    for t, s, b, e in slices("n12", 0, [(92430, 92910), (94150, 94400)]):
        if t % 2:
            continue
        ans = a.plan(s, t, None)
        if not ans:
            continue
        guard(ans["code"])
        taps[ans["nav"]] += 1
        if ans["nav"].startswith(("vault_", "above_", "buffer_")):
            signals.append([t, ans["nav"], ans["code"]])
    assert signals and taps["vault_echo0"] + taps["vault_echo1"] > 0
    print("echo changes", dict(taps))
    return signals


if __name__ == "__main__":
    assert __debug__
    pulse()
    n = sys.argv[1]
    dest = LOG / "regression" / n
    dest.mkdir(exist_ok=False, parents=True)
    seal(
        dest / "manifest.json",
        manifest(
            [
                BASE / f
                for f in (
                    "salvo.py",
                    "ripples.py",
                    "mechanisms.py",
                    "defense_checks.py",
                    "duel.py",
                    "audit.py",
                )
            ]
            + [
                batch("n12") / "0001.jsonl.gz",
                batch("n12") / "0000.jsonl.gz",
                batch("n11") / "0001.jsonl.gz",
            ]
        ),
    )
    new = archer("n12", 1, (57400, 65107))
    assert new["turn"] and new["turn"][0][1] < 0 and any(q[1] for q in new["early"])
    previous = archer("n11", 1, (64000, 65324))
    assert previous["turn"] and previous["turn"][0][1] > 0
    cases = surge()
    assert any(z[2] for z in cases)
    signals = duel()
    seal(
        dest / "offline.json",
        dict(
            interpretation="warning only. No alternative-world outcomes",
            n12=new,
            n11=previous,
            front=cases,
            duel=signals,
        ),
    )
