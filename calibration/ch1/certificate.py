"""Create an explicit, inspectable chapter verdict. Does not launch the client."""

from basech import *
from independent_chapter import inspect, Archive
from impact_view import revised
import html
from publish import table, para, links, rate, number, block, esc


def records(names):
    raw = Archive(ROOT)
    experiments = []
    for n in names:
        folder = LOG / "results" / n
        v = read(folder / "chapter-proof.json")
        details = revised(raw, n)
        q = read(lockfile(n))
        assert v["registry"] == sha(lockfile(n))
        assert len(details) == len(q["plan"]) == v["total"]
        assert sum(r["full"] for r in details) == v["full"]
        assert sum(r["kill"] for r in details) == v["kill"]
        assert sum(r["boss"] for r in details) == v["boss"]
        assert len(set(t["seed"] for t in details)) == len(details)
        if v["version"] == "chapter-eval":
            assert v["total"] == 10
            assert v["passed"] == (v["full"] >= 3 and v["unique"] >= 2)
            assert (
                q["first_run"]
                and read(LOG / "results" / q["first_run"] / "chapter-proof.json")["full"] > 0
            )
        experiments.append((q, v, details))
    return experiments


def category(v):
    return {"chapter-dev": "整章开发", "boss-dev": "关底练习", "chapter-eval": "冻结整章"}[
        v["version"]
    ]


def verdict(name):
    trials = sorted(
        [
            f.stem
            for f in ORDER.glob("*.json")
            if read(f)["kind"] in ("chapter-dev", "boss-dev", "chapter-eval")
            and (LOG / "results" / f.stem / "chapter-proof.json").is_file()
        ],
        key=lambda n: read(lockfile(n))["time"],
    )
    sheets = records(trials)
    eligible = [q for q in sheets if q[1]["version"] == "chapter-eval"]
    dev = [q for q in sheets if q[1]["version"] == "chapter-dev"]
    first = next(((v, r) for _, v, rows in dev for r in rows if r["full"]), None)
    last = eligible[-1] if eligible else None
    final = last[1] if last else {}
    complete = bool(final.get("passed"))
    header = "本次还没有完成从普通模式第一章入口到第二章输入确认的全流程证据。"
    if first:
        header = f"首次完整通关来自 {first[0]['name']} 的第 {first[1]['id'] + 1} 局（记录编号 {first[1]['id']}）。"
        if not last:
            header += f" 该开发批共 {first[0]['total']} 局，{first[0]['boss']} 局到达关底，{first[0]['full']} 局完整通过。这里不报告未封存的盲测。"
    if last:
        header += f" {final['name']} 的 {final['total']} 局中，{final['full']} 局完成整章，覆盖 {final['unique']} 条不同路线，{final['dead']} 局死亡，{sum('timeout' in r['status'] for r in last[2])} 局超时。"
    if complete:
        header += (
            " 达到预登记的可重复完成标准。十局只代表本地该版本的实测，不推断总体胜率或超越人类。"
        )
    tiers = []
    for q, v, rows in sheets:
        p = v["name"]
        tiers.append(
            [
                p,
                category(v),
                q["arm"],
                v["total"],
                v["dead"],
                v["boss"],
                rate(v["kill"], v["boss"]),
                rate(v["full"], v["total"]) if v["version"] != "boss-dev" else "仅练习",
                v["unique"],
                number(sum(r.get("loss", 0) for r in rows)),
                number(sum(r.get("heal", 0) for r in rows)),
                sum(len(r.get("issues", [])) > 0 for r in rows),
            ]
        )
    body = para(
        "关底练习从合法的隔离练习入口开始，不能计作整章成功。整章开发包含入口与交互诊断，逐批保留自愿停止与技术失败。冻结整章的每批 10 局独立计分，不能跨批合并。"
    ) + table(
        [
            "批次",
            "类别",
            "控制器",
            "分配",
            "死亡",
            "到达关底",
            "击杀 / 到达",
            "通关 / 全部",
            "成功路线",
            "实扣",
            "恢复",
            "含待核异常",
        ],
        tiers,
    )
    from progression import (
        short_review,
        technical_review,
        encounter_review,
        winning_evidence,
        interpretation,
    )

    body = winning_evidence(sheets) + short_review(sheets) + body
    if last:
        body += block("03", "最后冻结组逐局记录")
        details = []
        for r in last[2]:
            details.append(
                [
                    r["id"],
                    r["seed"],
                    esc(r["status"]),
                    r.get("frames", 0),
                    number(r.get("hp")),
                    number(r.get("loss")),
                    number(r.get("heal")),
                    number(r.get("shield")),
                    int(r["boss"]),
                    int(r["kill"]),
                    int(r["full"]),
                    number(r.get("response")),
                    " → ".join(esc(k.replace("(Clone)", "")) for k in r.get("route", [])),
                ]
            )
        body += table(
            [
                "编号",
                "种子",
                "终态",
                "帧数",
                "末帧 HP",
                "扣血",
                "恢复",
                "护盾",
                "到达",
                "击杀",
                "完成",
                "响应帧",
                "实际路线",
            ],
            details,
        )
    if first:
        proof = first[1]
        body += block("04", "首次完整成功的各房证据")
        body += table(
            [
                "序号",
                "场景",
                "接管帧",
                "结束帧",
                "入房 HP",
                "末帧 HP",
                "实扣",
                "恢复",
                "有效输出",
                "逐房金币",
                "进入时装备",
            ],
            [
                [
                    m["room"],
                    esc(m["map"]),
                    m["start"],
                    m["end"],
                    number(m["start_hp"]),
                    number(m["end_hp"]),
                    number(m["took"]),
                    number(m["healed"]),
                    number(m["hits"]),
                    str(m["gold"]) + " → " + str(m["final_gold"]),
                    esc(", ".join(m["entry_items"])),
                ]
                for m in proof["rooms"]
            ],
        )
    if sheets:
        body += "<details><summary>每批原始入口与逐局复核</summary>"
        for q, v, rows in sheets:
            sub = LOG / "results" / v["name"]
            body += links(
                [
                    (lockfile(v["name"]), v["name"] + " 预登记"),
                    (sub / "chapter-proof.json", "验收"),
                    (sub / "chapters.csv", "逐局"),
                    (sub / "steps.json", "资源与节点原表"),
                    (LOG / "outgoing" / v["name"] / "corrections.json", "输出去重"),
                    (batch(v["name"]) / "session.json", "客户端回执"),
                ]
            )
        body += "</details>"
    issue = Counter()
    for q, v, rows in sheets:
        if q["kind"] == "boss-dev":
            continue
        for r in rows:
            if not r["full"]:
                issue[(r["status"], (r.get("rooms") or [{}])[-1].get("map", ""))] += 1
    limits = para(
        "实机测试使用本地受保护的遥测插件、每帧正常输入与原始结算。已知地图经过调试的结果不具备从未加载布局的独立性。召回率、几何预估和出招回执不能代替实际低承伤与成功通关。"
    )
    limits += interpretation(sheets)
    if issue:
        limits += table(
            ["未通关终态", "最后场景", "局数"],
            [[esc(k), esc(where), v] for (k, where), v in issue.most_common()],
        )
    from episode_review import failures, integrity, handoffs, final_summary, validation_links
    from final_study import section

    choices = dict(
        visual=final_summary(sheets),
        evidence_tests=validation_links(),
        detail=section() + failures(sheets) + integrity() + handoffs(sheets),
        qualified=complete,
        report=header,
        table=body,
        limits=limits,
        version=name,
        diagnostic=technical_review(sheets) + encounter_review(),
    )
    if last:
        choices.update(
            arrival=rate(final["boss"], final["total"]),
            kill=rate(final["kill"], final["boss"]),
            ratio=rate(final["full"], final["total"]),
        )
    if complete:
        assert (LOG / "replay" / "best.html").exists()
        assert first
        assert all(
            n != final["name"] for n in trials if read(lockfile(n))["time"] > last[0]["time"]
        )
    return choices


if __name__ == "__main__":
    tag = sys.argv[1]
    result = verdict(tag)
    path = LOG / "certificates" / (tag + ".json")
    seal(path, result)
    if "--final" in sys.argv:
        assert result["qualified"]
        seal(LOG / "final.json", result)
    print(tag, result["qualified"], result["report"])
