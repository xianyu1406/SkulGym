"""Final case documentation for the first successful independent cohort.
Never imported by a policy. Reported facts must match the raw archive."""

from basech import *
from impact_view import revised, Archive
from inspectch import sample
from publish import para, block, links, number, table, esc
from progression import event_link

CASES = {
    0: (
        27206,
        "普通战死亡",
        "进最后一房时有 20 HP。两次冲刺冷却期间失去 14 HP，最后在施法期间损失其余 6 HP。",
    ),
    2: (
        24653,
        "跨层接战失败",
        "仍有火焰和冰霜法师各一名。长时间在低台与上升段之间来回，未能建立有效接战。",
    ),
    4: (
        19671,
        "资源警报及死亡",
        "过门时的生命从 19 增至 21.5。此后在下一房多次受伤，最后 1 HP 耗尽。跨房警报原样保留。",
    ),
    6: (29535, "跨层接战失败", "同样剩下两名法师，多次调整落点后又回到原高度。"),
    7: (
        7771,
        "探索失败",
        "已知可见敌人清零，门还未激活。在较低一侧反复走动，没有抵达能够推进后续流程的位置。",
    ),
}


def analyze():
    n = "final02"
    rows = revised(Archive(ROOT), n)
    folder = LOG / "diagnosis" / n / "final-review"
    folder.mkdir(parents=True, exist_ok=True)
    assert not any(folder.iterdir()), "preserve the original analysis"
    assert len(rows) == 10 and {r["id"] for r in rows if not r["full"]} == set(CASES)
    counters = Counter()
    examples = []
    recoveries = []
    for x in rows:
        i = x["id"]
        assert abs(100 - x["loss"] + x["heal"] - x["hp"]) < 0.0001
        if x["full"]:
            assert not x["issues"]
            assert x["phase_damage"] == {"0": 1079.0, "1": 1080.0}
            assert x["response"] == x["frames"]
            continue
        at, kind, explain = CASES[i]
        tail = x["rooms"][-1]
        if x["status"] == "combat_timeout":
            assert tail["map"] == "08(Clone)" and tail["end"] - tail["start"] == 6200
        if i == 4:
            assert x["issues"] == [[19868, "resource discontinuity"]]
        f = runs(n)[i]
        assert sha(batch(n) / f["file"]) == f["sha256"]
        action = None
        for t, s, d, e in sample(n, i, None):
            z = e["state"]
            if t + 1 == at:
                action = dict(
                    scene=s["map"],
                    before_touch=s["hp"],
                    after_touch=z["hp"],
                    key=e["key"],
                    command=d["nav"],
                )
            if i == 4 and abs(e["heal"] - 2.5) < 1e-5:
                recoveries.append(
                    dict(
                        t=t + 1,
                        room=s["room"],
                        scene=s["map"],
                        hp_before=s["hp"],
                        hp_after=z["hp"],
                        key=e["key"],
                        blocked=z["blocked"],
                        cap=s["maxHp"],
                        coins=z["gold"] - s["gold"],
                        same_items=s["items"] == z["items"],
                    )
                )
        assert action and t + 1 == x["frames"]
        if i in (2, 6):
            assert sorted(z["enemyNames"]) == ["FlameWizard", "GlacialWizard"]
        if i == 7:
            assert z["enemyCount"] == 0
            assert not any(o["active"] and o["gate"] for o in obj(z))
        if i == 0:
            assert abs(tail["start_hp"] - 20) < 0.001
        counters[kind] += 1
        examples.append(
            dict(
                id=i,
                reason=kind,
                where=tail["map"],
                start=tail["start"],
                at=at,
                last=x["frames"],
                hp=x["hp"],
                issues=typed(x["issues"]),
                explanation=explain,
                **action,
            )
        )
    at = [v for v in recoveries if v["room"] == 9 and v["t"] >= 19189]
    assert [v["t"] for v in at] == [19189, 19430, 19671]
    assert at[-1]["blocked"] and at[-1]["key"] == 0 and at[-1]["same_items"] and not at[-1]["coins"]
    assert at[-1]["hp_before"] == 19 and at[-1]["hp_after"] == 21.5
    csvout(folder / "failures.csv", examples)
    csvout(folder / "increments.csv", recoveries)
    seal(
        folder / "facts.json",
        dict(
            causes=counters,
            changes=at,
            code=sha(Path(__file__)),
            source=sha(batch(n) / "session.json"),
        ),
    )
    print(typed(counters))


def section():
    home = LOG / "diagnosis/final02/final-review"
    if not (home / "facts.json").exists():
        return ""
    path = LOG / "replay/final.html"
    rows = csvread(home / "failures.csv")
    b = block("01", "最终五个失败案例")
    data = []
    for m in rows:
        trigger = int(m["at"])
        data.append(
            [
                m["id"],
                m["reason"],
                m["where"].replace("(Clone)", ""),
                event_link(path, int(m["id"]), trigger, number(trigger)),
                m["explanation"],
            ]
        )
    b += table(["编号", "结果", "房型", "复看帧", "证据"], data)
    b += para(
        "三个超时都标为 08(Clone)，其中两次在接敌时反复上下移动，一次在清除已见敌人后没有找到下一步。相同名称有不同地形，不能根据编号写固定路线。两次死亡均计为失败。"
    )
    b += para(
        "编号 4 的第 19,189、19,430、19,671 帧三次各恢复 2.5 HP。第三次处在输入锁定的过场，没有按键、消费或背包变化。间隔与持续恢复一致，来源没有被直接确认。该局未计胜。十局逐帧生命收支差额均为 0，五个正式胜局都没有资源或身份异常。"
    )
    b += links(
        [
            (home / "failures.csv", "失败帧索引"),
            (home / "increments.csv", "跨房恢复记录"),
            (LOG / "results/final02/steps.json", "原始评分明细"),
        ]
    )
    return b


if __name__ == "__main__":
    analyze()
