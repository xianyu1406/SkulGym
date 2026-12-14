"""Reconstruct the supplied V5.4 end-of-room audit directly from archived frame records."""

from common55 import *
from progress55 import Wave, available


def inspect_old(t, p):
    file = V54 / p / t["file"]
    assert sha(file) == t["sha256"]
    f = []
    actions = {}
    for r in stream(file):
        if r["kind"] == "decision":
            actions[r["t"]] = r
        elif r["kind"] in ("frame", "arrival"):
            f.append(r["state"])
    n = t["goal_tick"]
    last = t.get("interaction") or len(f)
    presses = [j for j, d in actions.items() if d["nav"] == "interact"]
    claim = next((j for j, d in actions.items() if d["nav"] == "claim"), None)
    end = claim or last
    clear = [
        j for j, s in enumerate(f[:end], 1) if n and j >= n and s["cleared"] and not s["enemyCount"]
    ]
    who = actions[claim]["gate"]["award"].split("/")[0] if claim else ""
    again = (
        next((k for k in range(clear[0] + 1, end + 1) if f[k - 1]["enemyCount"]), None)
        if clear
        else None
    )
    j = end
    if clear:
        while j > n and f[j - 2]["cleared"] and not f[j - 2]["enemyCount"]:
            j -= 1
    items = max(sum(o["category"] == "DroppedGear" for o in obj(s)) for s in f[end - 1 : last])
    wave = Wave()
    change = []
    for k, s in enumerate(f[:last], 1):
        if wave.observe(s, k, claim is not None and k > claim):
            change.append(
                dict(
                    phase=p,
                    id=t["id"],
                    tick=k,
                    event=wave.kind,
                    zero=wave.zero,
                    waves=wave.wave,
                    revoked=wave.revoked,
                    hostile=s["enemyCount"],
                    cleared=s["cleared"],
                )
            )
    stop = f[last - 1]
    fields = [
        p,
        "%s-%03d" % (p, t["id"]),
        t["seed"],
        t["map"][:2] + "房",
        n,
        clear[0] if clear else None,
        again,
        j if clear else None,
        claim,
        who,
        items,
        stop["gold"] - f[claim - 1]["gold"] if claim else None,
        len(stop["items"]),
        presses[-1] if presses else None,
        t.get("room_frame"),
        t.get("recovered"),
        t["new_map"][:2] + "房" if t.get("exit_confirmed") else "未换房",
        100.0,
        t["loss"],
        f[-1]["hp"],
        stop["kills"],
        len(f),
        t["file"],
        " / ".join(map(str, presses)),
    ]
    return [str(x) if x is not None else "" for x in fields], change


def audit(dest):
    base = csvread(OUT / "SkulGym-V5.4-room-audit.csv")
    got = []
    events = []
    for row in base:
        arm = row["组别"]
        i = int(row["回合"].split("-")[1])
        t = read(V54 / arm / "session.json")["trials"][i]
        values, changes = inspect_old(t, arm)
        report = dict(zip(row, values, strict=True))
        assert row == report, (i, [(k, row[k], v) for k, v in report.items() if row[k] != v])
        got.append(report)
        events.extend(changes)
    csvout(dest / "prior.csv", got)
    csvout(dest / "prior-waves.csv", events)
    assert len(got) == 16
    print("prior", len(got) * len(got[0]), "fields checked")


if __name__ == "__main__":
    audit(OUT)
