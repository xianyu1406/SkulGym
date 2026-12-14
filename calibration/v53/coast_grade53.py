"""Mechanism study. Rebuild all actions, receipts and attributed HP independently."""

from common53 import *
from threat53 import actors
from audit_coast53 import audit, measure
from coast_plan53 import choose


def check_panel(dest):
    folder = OUT / "coast"
    lock = OUT / "coast-lock.json"
    m = read(folder / "session.json")
    check(m)
    verify(read(lock)["files"])
    assert m["lock"] == sha(lock)
    planned, cases = choose()
    assert planned == read(OUT / "coast-order.json")
    obs = []
    examples = []
    networks = actors(True)
    for t, q in zip(m["trials"], planned, strict=True):
        assert all(t[k] == v for k, v in q.items())
        raw = audit("coast", t, networks)
        score = measure("coast", t, raw)
        names = {}
        state = None
        step = 0
        account = Counter()
        for r in stream(folder / t["file"]):
            if "state" not in r:
                continue
            old = state
            state = r["state"]
            names.update(zip(state["enemyIds"], state["enemyNames"]))
            if r["kind"] == "frame":
                step += 1
                _, hits, amount = hp_events(state, t["ids"], names)
                assert amount == r["loss"]
                for e in hits:
                    account[e["cause"]] += e["amount"]
                    if e["cause"] == "keeper":
                        account["contacts"] += 1
                        account["evaded"] += int(e["evading"] and not e["amount"])
        for d in raw["decisions"]:
            if d["cancel_risk"]:
                tick = d["t"]
                segment = raw["frames"][tick : tick + 4]
                examples.append(
                    dict(
                        id=t["id"],
                        name=t["name"],
                        arm=t["arm"],
                        rep=t["rep"],
                        tick=tick,
                        proposed=d["proposed"],
                        code=d["code"],
                        held=d["held"],
                        eta=d["eta"],
                        safe_ticks=sum(f["safe"] for f in segment),
                        attack=sum(bool(f["swing"]) for f in segment),
                        loss=sum(f["loss"] for f in segment),
                        eva=sum(
                            z[3] for f in segment for z in f["contacts"] if z[-1] == "ForestKeeper"
                        ),
                    )
                )
        obs.append(
            dict(
                id=t["id"],
                name=t["name"],
                arm=t["arm"],
                rep=t["rep"],
                valid=score["valid"],
                win=score["win"],
                clean=score["clean"],
                loss=score["loss"],
                keeper=account["keeper"],
                melee=account["target"] + account["extra"],
                contacts=account["contacts"],
                evaded=account["evaded"],
                risk=sum(d["cancel_risk"] for d in raw["decisions"]),
                holds=sum(d["held"] for d in raw["decisions"]),
                frames=score["frames"],
                miss=score["miss"],
                dash=score["dash"],
                file=t["file"],
                sha256=t["sha256"],
            )
        )
    summary = []
    for key, v in group(obs, "arm"):
        durations = [s["frames"] for s in v if s["win"]]
        summary.append(
            key
            | dict(
                n=len(v),
                **{
                    k: sum(s[k] for s in v)
                    for k in "valid win clean loss keeper melee contacts evaded risk holds miss dash".split()
                },
                median=float(np.median(durations)),
                p95=float(np.percentile(durations, 95)),
            )
        )
    csvout(dest / "coast-summary.csv", summary)
    csvout(dest / "coast-episodes.csv", obs)
    csvout(dest / "coast-cancellations.csv", examples)
    print(summary)


if __name__ == "__main__":
    check_panel(OUT)
