"""Per-trial denominators, observed threats, paired and clustered comparisons."""

from statistics import median
import numpy as np
from common41 import CFG, write, read, csvout
from seal41 import POLICIES

LABELS = {"agent": "V4.1", "model": "V4 冻结 PPO", "ppo4": "四帧基础", "guard": "主动防御规则"}
GROUPS = {
    "all": "全部分配",
    "near": "指定近端",
    "far": "指定远端",
    "free": "自由接近",
    "turn": "转向与跨侧",
    "ready": "晚期前摇",
    "early": "早期前摇",
    "double": "交错前摇",
    "cold": "冲刺冷却",
    "cold-late": "冷却且临近判定",
}
OBSERVED = (
    "opening",
    "late_available",
    "opening_cast",
    "no_wind",
    "cd0",
    "cd1-8",
    "cd9-16",
    "cd17+",
    "eta1-4",
    "eta5-12",
    "eta13+",
    "both",
    "within1",
    "within2",
    "beyond2",
    "slot0",
    "slot1",
)
MEASURES = "kill clean loss attack_requests attack_starts casts attack_A attack_B miss dash_requests dash_starts ineffective damage attack_damage opportunities contacts confirmed active_evade clean_counter b1 b1_contact full chain_any no_cast_clean".split()


def describe(t, r, domain):
    s = t["summary"]
    a = r["initial"]
    actors = a["actors"]
    wind = [(46 - e["phase"], i) for i, e in enumerate(actors) if e["wind"]]
    pairs = {(e["id"], e["seq"]) for e in actors if e["wind"]}
    fired = any((v[1], v[2]) in pairs for v in s["attack_times"])
    cd = round(a["cd"] * 42)
    distances = [round(e["x"] - a["x"], 5) for e in actors]
    eta, k = min(wind, default=(None, 0))
    dist = abs(distances[k]) if eta else None
    flags = [t["group"], t["binding"], "all", "slot" + str(t["slot"])]
    flags.append("cd0" if not cd else "cd1-8" if cd <= 8 else "cd9-16" if cd <= 16 else "cd17+")
    if wind:
        flags += [
            "opening",
            "eta1-4" if eta <= 4 else "eta5-12" if eta <= 12 else "eta13+",
            "within1" if dist <= 1 else "within2" if dist <= 2 else "beyond2",
        ]
        if len(wind) == 2:
            flags.append("both")
        if fired:
            flags.append("opening_cast")
        if eta <= 12 and not cd:
            flags.append("late_available")
    else:
        flags.append("no_wind")
    result = dict(
        domain=domain,
        **{
            k: t[k]
            for k in ("id", "name", "group", "binding", "policy", "rep", "slot", "seed", "hash")
        },
        scene="05(Clone)",
        source=t.get("file", ""),
        status=s["status"],
        flags=flags,
        cd=cd,
        chain_window=a["window"],
        charges_used=a["uses"],
        x=round(a["x"], 6),
        face=a["face"],
        hp=a["hp"],
        eta=eta,
        nearest_attack=k if eta else None,
        danger_distance=dist,
        opening_cast=fired,
        initial_count=len(wind),
        frames=s["frames"],
        kill_frame=s["kill_frame"],
        first_hit=s["first_hit"],
        first_damage=s["first_damage"],
        route=s["route"],
        **{m: s[m] for m in MEASURES},
    )
    for i, role in enumerate(("target", "other")):
        result.update(
            {
                f"{role}_{key}": actors[i][key]
                for key in ("id", "hp", "x", "dir", "phase", "seq", "wind")
            }
        )
        result[role + "_dx"] = distances[i]
    result["links"] = s["links"]
    return result


def stats(q):
    times = [r["kill_frame"] for r in q if r["kill"]]
    n = len(q)
    a = {k: sum(r[k] for r in q) for k in MEASURES}
    a.update(
        n=n,
        physical=len({r["name"] for r in q}),
        technical=sum(
            r["status"] in ("invalid_binding", "unconfirmed", "aborted", "technical") for r in q
        ),
        timeout=sum(r["status"] == "timeout" for r in q),
        initial=sum(r["initial_count"] > 0 for r in q),
        initial_fired=sum(r["opening_cast"] for r in q),
        median=float(median(times)) if times else None,
        p95=round(float(np.percentile(times, 95)), 3) if times else None,
        mean_frames=sum(times) / len(times) if times else None,
    )
    for k, den in (
        ("clean", n),
        ("kill", n),
        ("loss", n),
        ("miss", a["casts"]),
        ("b1", a["initial"]),
        ("full", n),
        ("active_evade", n),
        ("ineffective", n),
        ("dash_requests", n),
    ):
        a[k + "_rate"] = a[k] / den if den else None
    return a


def compare(q, group, peer, metric, cluster):
    primary = [t for t in q if t["policy"] == "agent" and group in t["flags"]]
    # Condition and repetition are paired. No matches by measured result.
    other = {(r["name"], r["binding"], r["rep"]): r for r in q if r["policy"] == peer}
    pairs = []
    for x in primary:
        y = other[x["name"], x["binding"], x["rep"]]
        if group not in y["flags"]:
            continue
        if metric == "frames" and not (x["kill"] and y["kill"]):
            continue
        diff = (x[metric] - y[metric]) * (1 if metric in ("clean", "kill", "b1") else -1)
        pairs.append((x["name"], diff))
    scores = [v for k, v in pairs]
    if cluster:
        scores = [sum(v for k, v in pairs if k == name) for name in sorted({k for k, v in pairs})]
    return dict(
        group=group,
        opponent=peer,
        metric=metric,
        unit="opening" if cluster else "trial",
        n=len(scores),
        wins=sum(v > 0 for v in scores),
        ties=sum(v == 0 for v in scores),
        losses=sum(v < 0 for v in scores),
    )


def tables(folder, trials, raw):
    sets = {"live": [describe(t, raw[t["id"]], "live") for t in trials]}
    for domain, key in (("sim", "simulation"), ("v4", "original")):
        sets[domain] = [describe(q, q, domain) for q in read(folder / f"{key}.json")]
    data = []
    scores = {}
    detail = []
    by = []
    pair = []
    for domain, q in sets.items():
        data.extend(q)
        for policy in POLICIES:
            if policy == "agent" and domain == "v4":
                continue
            rows = [r for r in q if r["policy"] == policy]
            for g in (*GROUPS, *OBSERVED):
                sub = [r for r in rows if g in r["flags"]]
                res = stats(sub)
                detail.append(dict(domain=domain, policy=policy, group=g, **res))
                scores[domain, policy, g] = res
            for c in read(CFG / "blind.json"):
                for b in ("near", "far", "both"):
                    sub = [
                        t for t in rows if t["name"] == c["name"] and b in ("both", t["binding"])
                    ]
                    by.append(
                        dict(domain=domain, policy=policy, name=c["name"], binding=b, **stats(sub))
                    )
        if domain != "v4":
            for group in (*GROUPS, "opening", "late_available"):
                for peer in POLICIES[1:]:
                    for metric in (
                        "clean",
                        "kill",
                        "frames",
                        "loss",
                        "miss",
                        "dash_requests",
                        "ineffective",
                        "b1",
                    ):
                        for cluster in (False, True):
                            pair.append(
                                dict(domain=domain, **compare(q, group, peer, metric, cluster))
                            )
    delta = []
    for p in POLICIES:
        for g in (*GROUPS, *OBSERVED):
            a = scores["live", p, g]
            b = scores["sim", p, g]
            for k in (
                "clean_rate",
                "kill_rate",
                "miss_rate",
                "loss_rate",
                "b1_rate",
                "full_rate",
                "active_evade_rate",
                "ineffective_rate",
                "dash_requests_rate",
                "median",
                "p95",
            ):
                den = (
                    "initial"
                    if k == "b1_rate"
                    else "casts"
                    if k == "miss_rate"
                    else "kill"
                    if k in ("median", "p95")
                    else "n"
                )
                delta.append(
                    dict(
                        policy=p,
                        group=g,
                        metric=k,
                        live_n=a[den],
                        sim_n=b[den],
                        live=a[k],
                        sim=b[k],
                        gap=a[k] - b[k] if a[k] != None and b[k] != None else None,
                    )
                )
    csvout(folder / "episodes.csv", data)
    csvout(folder / "metrics.csv", detail)
    csvout(folder / "gaps.csv", delta)
    csvout(folder / "conditions.csv", by)
    csvout(folder / "paired.csv", pair)
    write(folder / "summary.json", {"/".join(k): v for k, v in scores.items()})
    write(folder / "failures.json", [r for r in data if not r["clean"]])
    write(folder / "opening-misses.json", [r for r in data if r["initial_count"] and not r["b1"]])
    md = [
        "# V4.1 计分与配对复核",
        "",
        "[逐帧回放](replay.html) · [所有回合及起始状态](episodes.csv) · [分组指标](metrics.csv) · [模拟到真机差值](gaps.csv) · [按起点](conditions.csv) · [配对](paired.csv) · [首次分歧](first-gaps.csv) · [失败](failures.json)",
        "",
        "每个物理起点绑定近端和远端各两次。括号中的分母是该策略实际接管时已有前摇的回合数，零分母记为缺样。接管回击必须匹配初始攻击者和动作实例，再命中指定目标且全局无伤。严格链从计分后的首击起算，压制有效但不能证明接触回避。",
        "",
    ]
    for group, label in GROUPS.items():
        md.extend(
            [
                "## " + label,
                "",
                "| 策略 | 真机击杀 | 真机无伤 | 模拟无伤 | 无伤差 pp | 真机承伤 | 真机空挥 / 判定 | 接管回击（已有前摇） | 严格链 | 真机中位 / P95 帧 | 模拟中位 / P95 帧 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for p in POLICIES:
            a, b = scores["live", p, group], scores["sim", p, group]
            n = a["n"]
            b1 = f"{a['b1']}/{a['initial']}" if a["initial"] else "—"
            md.append(
                f"| {LABELS[p]} | {a['kill']}/{n} | {a['clean']}/{n} | {b['clean']}/{b['n']} | {100 * (a['clean_rate'] - b['clean_rate']):+.1f} | {a['loss']:g} | {a['miss']}/{a['casts']} | {b1} | {a['full']}/{n} | {a['median']} / {a['p95']} | {b['median']} / {b['p95']} |"
            )
        md.append("")
    md.extend(
        [
            "## 配对方法",
            "",
            "每个对手按准备序列、目标绑定和重复序号配对。逐起点胜负是同一物理起点下差值的合计符号，击杀时间仅比较双方完成击杀的回合。真机不假设内部随机流一致。",
            "",
            "| 对手 | 指标 | 回合胜 / 平 / 负 | 物理起点胜 / 平 / 负 |",
            "|---|---|---:|---:|",
        ]
    )
    for peer in POLICIES[1:]:
        for key, label in [
            ("clean", "无伤"),
            ("frames", "击杀更快"),
            ("miss", "空挥更少"),
            ("loss", "承伤更低"),
            ("ineffective", "多余请求更少"),
        ]:
            vals = [
                f"{r['wins']} / {r['ties']} / {r['losses']}"
                for r in pair
                if r["group"] == "all"
                and r["metric"] == key
                and r["domain"] == "live"
                and r["opponent"] == peer
            ]
            md.append(f"| {LABELS[peer]} | {label} | " + " | ".join(vals) + " |")
    md.extend(
        [
            "",
            "[按来源逐帧事件](events.csv.gz) · [同输入与独立闭环](frames.csv.gz) · [开局机会未确认记录](opening-misses.json) · [原始索引](raw-index.csv) · [在线推理复核](integrity.json)",
            "",
        ]
    )
    (folder / "RESULTS.md").write_text("\n".join(md), encoding="utf8", newline="\n")
    return sets
