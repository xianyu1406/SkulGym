"""Retrospective trigger and follow-through measurements using sealed panels."""

from basech import *
from inspectch import sample
from defensive import predictions
from statistics import mean


def evaluate(panel, spec):
    log = LOG / "diagnosis" / panel / "evasion"
    log.mkdir(exist_ok=True, parents=True)
    if (log / "report.json").exists():
        raise FileExistsError(log)
    data = []
    steps = []
    summary = []
    for trial in runs(panel):
        stage = trial["arm"]
        i = trial["id"]
        out = dict(
            phase=panel,
            id=i,
            seed=trial["seed"],
            arm=stage,
            status=trial["status"],
            room=trial.get("map"),
        )
        if not trial.get("sha256") or trial["status"] == "technical":
            summary.append(out | dict(measured=0))
            continue
        decisions = []
        times = []
        answers = []
        actions = Counter()
        seen = set()
        hurt = Counter()
        active = None
        for j, s, d, e in sample(panel, i, None):
            if e.get("transition"):
                times.append((0, 0, 0, 0, None, False, []))
                continue
            seen.update(s["enemyIds"])
            if d["t"] == j:
                decision = predictions(s, spec)
                actions["decisions"] += 1
                if decision:
                    actions["forecast_windows"] += 1
                if d.get("proactive") is not None:
                    assert decision == d["proactive"], (panel, i, j)
                label = d["defense"] if d.get("defense") else "none"
                if label in ("animation_guard", "complete_evasion", "conserve"):
                    actions[label] += 1
                    decisions.append((j, decision, d, s["motionClip"]))
                active = (j, label)
            for q in e["ledger"]["contacts"]:
                if q["damage"]:
                    kind = "unbound" if q["uid"] not in seen else q["channel"]
                    hurt[kind] += q["damage"]
            times.append(
                (
                    e["loss"],
                    e["dealt"],
                    e["dash"],
                    sum(1 for q in e["ledger"]["contacts"] if q["evaded"]),
                    s["room"],
                    e["state"]["grounded"],
                    e["deaths"],
                )
            )
            if active:
                lead = j - active[0]
                if active[1] == "animation_guard" and e["dash"] and lead < 4:
                    actions["started"] += 1
            if d["code"] in (12, 13, 14) and j == d["t"]:
                actions["skill_requests"] += 1
            for q in e["hits"]:
                if q[-1] == "Skill":
                    actions["skill_hits"] += 1
                    actions["skill_damage"] += q[1]
        for j, w, d, before in decisions:
            after = [s for s in times[j : j + 90] if s[4] == times[j][4]]
            receipt = any(x[2] for x in after[:4])
            evidence = sum(x[3] for x in after[:13])
            data.append(
                out
                | dict(
                    t=j,
                    reason=d["defense"],
                    task=d["task"],
                    plan=d["base"],
                    sent=d["code"],
                    prior=before,
                    expected=typed(w),
                    started=receipt,
                    evaded13=evidence,
                    damage13=sum(v[0] for v in after[:13]),
                    valid=len(after),
                    hp90=sum(v[0] for v in after),
                    output90=sum(v[1] for v in after),
                    grounded90=sum(v[5] for v in after),
                    kills90=sum(len(v[6]) for v in after),
                )
            )
        summary.append(
            out
            | dict(
                measured=1,
                loss=trial["loss"],
                health=trial["hp"],
                **{
                    k: actions[k]
                    for k in (
                        "decisions",
                        "forecast_windows",
                        "conserve",
                        "animation_guard",
                        "started",
                        "complete_evasion",
                        "skill_requests",
                        "skill_hits",
                        "skill_damage",
                    )
                },
                by_origin=typed(dict(hurt)),
            )
        )
    csvout(log / "exchanges.csv", data)
    csvout(log / "rollouts.csv", summary)
    answer = {}
    for tags, rows in group(summary, "arm"):
        k = tags["arm"]
        fleet = [v for v in data if v["arm"] == k and v["reason"] == "animation_guard"]
        answer[k] = {
            "n": len(rows),
            "triggers": len(fleet),
            "started": sum(z["started"] for z in fleet),
            "evaded_event_window": sum(z["evaded13"] > 0 for z in fleet),
            "hp_loss_window": sum(z["damage13"] > 0 for z in fleet),
            "complete90": sum(z["valid"] == 90 for z in fleet),
            "no_loss_and_progress": sum(
                z["valid"] == 90 and z["hp90"] == 0 and z["output90"] > 0 for z in fleet
            ),
            "hp": sum(r.get("loss", 0) for r in rows),
            "skill_out": sum(r.get("skill_damage", 0) for r in rows),
        }
    seal(log / "report.json", answer)
    print(panel, typed(answer))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        cfg = LOG / "versions" / p / "configs/ch1/phasepriors.json"
        evaluate(p, read(cfg)["profiles"])
