"""Publish the one-page decision only after the independent checks.
This entry point cannot schedule, start, or resume a game client.
"""

from basech import *
from chapterplan import passed
from independent import Archive
from impact_view import revised

GATES = {
    "historical": "历史回归",
    "loop": "07 横移专项",
    "fall": "避险困难",
    "lower": "下降困难",
    "untrained": "本轮留出单房",
    "pair": "连续两房",
}


def all_events(home):
    return [n for _, n in sorted((read(f)["time"], f.stem) for f in home.glob("*.json"))]


def build(tag, last_id, model_tag):
    arc = Archive(ROOT)
    ranking = all_events(ORDER)
    formal = [n for n in ranking if read(lockfile(n))["kind"] == "chapter-eval"]
    assert last_id == formal[-1] == ranking[-1]
    last = read(lockfile(last_id))
    passing = read(LOG / "results" / last_id / "chapter-proof.json")
    assert (
        passing["passed"]
        and passing["full"] >= 3
        and passing["unique"] >= 2
        and passing["total"] == 10
    )
    gate = last["prior_gate"]
    assert passed(gate) == last["arm"]
    evidence = read(LOG / "champions" / last["first_run"] / "handover.json")
    assert evidence["policy"] == last["policy_sources"] and evidence["networks"] == last["networks"]
    assert evidence["budgets"] == last["config"]["budgets"]
    verify(evidence["resources"])
    all_ok = read(LOG / "integrity/final/manifest.json")
    assert all_ok["batches"] == len(ranking)
    verify(all_ok["files"])
    check = read(LOG / "champions/witness-all.json")
    validated = {(v["name"], int(v["id"])): v for v in check}
    checks = []
    approval = read(LOG / "results" / gate / "gate.json")
    assert approval["passed"]
    for k, category in GATES.items():
        stat = approval[k]
        assert stat["valid"] and (k == "loop" or stat["passed"])
        detail = "，".join(
            key.replace("(Clone)", "") + " × " + str(value)
            for key, value in sorted(stat["wins"].items())
        )
        checks.append(
            dict(
                项目=category,
                分组=gate,
                分母=stat["n"],
                参考完成=int(stat["baseline"]["success"]),
                实际完成=int(stat["candidate"]["success"]),
                死亡=int(stat["candidate"]["death"]),
                到达树人="",
                击杀树人="",
                结论="单列" if k == "loop" else "通过",
                说明=detail,
            )
        )
    for n in formal:
        q = read(lockfile(n))
        assert len(q["plan"]) == len(runs(n)) == 10
        z = read(LOG / "results" / n / "chapter-proof.json")
        rows = revised(arc, n)
        assert z["registry"] == sha(lockfile(n))
        assert len(set(x["seed"] for x in rows)) == 10
        wins = [x for x in rows if x["full"]]
        count = len({tuple(x["route"]) for x in wins})
        assert z["unique"] == count and z["full"] == len(wins)
        assert z["passed"] == (len(wins) >= 3 and count >= 2)
        for x in wins:
            w = validated[n, x["id"]]
            assert x["response"] == w["frames"] == w["control"]["t"]
            assert (
                x["kill"]
                and x["mid_clear"]
                and x["entry"]
                and not x["practice"]
                and not x["issues"]
            )
            assert len(w["death_ids"]) == 1 and w["control"]["ack"]
        checks.append(
            dict(
                项目="普通第一章整章",
                分组=n,
                分母=10,
                参考完成="",
                实际完成=z["full"],
                死亡=z["dead"],
                到达树人=z["boss"],
                击杀树人=z["kill"],
                结论="通过" if z["passed"] else "未通过",
                说明=f"成功路线 {count} 种。独立十局，不跨批合并。",
            )
        )
    model = ROOT.parent / ("SkulAgent-" + model_tag + ".zip")
    assert model.is_file()
    package = json.loads(
        (LOG / "logs" / f"test-model-{model_tag}.txt").read_text("utf-8-sig").strip()
    )
    assert package["artifact"] == sha(model)
    assert package["version"] in (sha(lockfile(last_id)), sha(lockfile(last["first_run"])))
    card = LOG / "acceptance.csv"
    if card.exists():
        raise FileExistsError(card)
    csvout(card, checks)
    banner = (
        "|项目|分组|A 完成|实际完成|死亡|树人击杀 / 到达|结论|\n|---|---|---:|---:|---:|---:|---|\n"
    )

    def ratio(a, b):
        return str(a) + "/" + str(b) if a != "" else "—"

    for c in checks:
        banner += (
            "|"
            + "|".join(
                [
                    c["项目"],
                    c["分组"],
                    ratio(c["参考完成"], c["分母"]),
                    ratio(c["实际完成"], c["分母"]),
                    str(c["死亡"]),
                    ratio(c["击杀树人"], c["到达树人"]),
                    c["结论"],
                ]
            )
            + "|\n"
        )
    detail = (
        f"普通模式第一章达到预登记验收线。{last_id} 共 10 个新起点，确认 {passing['full']} 次完整通过，覆盖 {passing['unique']} 条成功路线。\n\n第一章胜局均在下一章入口实际响应方向键后停止。整批已结束，没有后续游戏任务。该成绩说明能重复完成，不代表稳定胜率或超越人类。\n\n"
        + banner
    )
    detail += f"\n[总报告](../SkulGym-Chapter1-{tag}.html) · [最终回放](reports-ch1/replay/final.html) · [首次通关](reports-ch1/replay/chronicle.html) · [评分明细](reports-ch1/acceptance.csv) · [独立复核](reports-ch1/champions/witness-all.json) · [推理包](../{model.name}) · [复算说明](REPRODUCE-Chapter1.md)\n\n需要再次核对时只运行离线脚本 `.\\Reproduce-Chapter1.ps1`。"
    for k in ("best", "chronicle", "final"):
        p = LOG / "replay" / (k + ".html")
        assert p.is_file() and sha(p) == read(p.with_suffix(".json"))["sha"]
    seal(
        LOG / "delivery.json",
        dict(
            tag=tag,
            model=model.name,
            model_sha=sha(model),
            last=last_id,
            registration=sha(lockfile(last_id)),
            evidence=sha(LOG / "results" / last_id / "chapter-proof.json"),
            criteria=sha(card),
            sets=formal,
            summary=passing,
        ),
    )
    note(
        last_id,
        "verified",
        detail,
        10,
        10,
        "",
        formal=formal,
        offline=".\\Reproduce-Chapter1.ps1",
        registration=sha(lockfile(last_id)),
        verdict=passing,
        artifact=model.name,
    )
    print("Decision written", typed(passing))


if __name__ == "__main__":
    build(*sys.argv[1:])
