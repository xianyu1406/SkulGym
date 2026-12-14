"""Score only warning coverage on prerecorded observations. Shadow controller
actions are suggestions and cannot establish a live evasion or clear."""

from basech import *
from duel import Duel, threats
from journey import view, control
from chapter import guard
from collections import deque


def assess(n, i, room):
    tr = runs(n, False)[i]
    raw = batch(n) / tr["file"]
    assert tr["sha256"] == sha(raw)
    z = next(u for u in tr["regions"] if u["room"] == room)
    ctl = Duel()
    windows = deque(maxlen=36)
    approaches = []
    test = []
    kinds = Counter()
    poses = Counter()
    prev = None
    with gzip.open(raw, "rb") as file:
        t = 0
        for line in file:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if t < z["start"]:
                continue
            if t > z["end"]:
                break
            e = json.loads(line)
            s = e["state"]
            if prev and t > z["start"] and prev["room"] == room:
                q = view(prev)
                actors = entities(q)
                roster = {u["uid"]: u for u in actors}
                if control(prev):
                    intent = ctl.plan(q, t - 1, None)
                    if intent:
                        guard(intent["code"])
                        kinds[intent["nav"]] += 1
                        if intent["warning"]:
                            for v in intent["warning"]:
                                item = dict(
                                    uid=v["uid"],
                                    t=t - 1,
                                    kind=v["role"],
                                    eta=v["eta"],
                                    pose=roster[v["uid"]]["clip"],
                                    decision=intent["nav"],
                                )
                                windows.append(item)
                                approaches.append(item)
                for h in e["ledger"]["contacts"]:
                    uid = h["uid"]
                    if not (h["evaded"] or h["damage"] or h["absorbed"]) or uid not in roster:
                        continue
                    actor = roster[uid]
                    same = [u for u in windows if u["uid"] == uid and 3 <= t - u["t"] <= 24]
                    exact = [u for u in same if abs(t - u["t"] - u["eta"]) <= 5]
                    before = [u for u in exact if t - u["t"] >= 6]
                    warn = (before or exact or [None])[0]
                    test.append(
                        dict(
                            t=t,
                            uid=uid,
                            clip=actor["clip"],
                            age=actor["age"],
                            evaded=int(h["evaded"]),
                            loss=h["damage"],
                            at=warn["t"] if warn else None,
                            kind=warn["kind"] if warn else "",
                            lead=t - warn["t"] if warn else None,
                            error=t - warn["t"] - warn["eta"] if warn else None,
                        )
                    )
            prev = s
    return approaches, test, kinds


def job(tag, n, i, r):
    folder = LOG / "duels" / tag
    folder.mkdir(exist_ok=False, parents=True)
    seal(
        folder / "source.json",
        dict(
            note="development overlay; observable warning within five frames of actual, 3..24 prior. No inferred performance.",
            n=n,
            i=i,
            room=r,
            source=sha(BASE / "duel.py"),
            check=sha(Path(__file__)),
        ),
    )
    a, m, c = assess(n, i, r)
    csvout(folder / "prediction.csv", a)
    csvout(folder / "observed.csv", m)
    summary = dict(
        found=sum(v["lead"] is not None for v in m),
        total=len(m),
        six=sum((v["lead"] or 0) >= 6 for v in m),
        observed_damage=sum(x["loss"] for x in m),
        unmatched=[row["t"] for row in m if not row["lead"]],
        shadow_calls=c,
    )
    seal(folder / "summary.json", summary)
    print(summary)


if __name__ == "__main__":
    job(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
