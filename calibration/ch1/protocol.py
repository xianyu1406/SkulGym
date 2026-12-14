"""Registration, checkpoints and disjoint independent evaluation allocations."""

from basech import *
from score55 import geometry
import argparse

CASELIST = [
    (
        "18",
        "dev",
        16,
        232,
        "execution",
        "在同高断口前已看到对面支撑，低层却连用冲刺。改为跳过缺口，落在连续支撑再输出。",
    ),
    (
        "34",
        "dev",
        13,
        424,
        "risk",
        "已到达窄台。原地冲刺的预期落点越过边缘，先限制没有承接面的地面冲刺。",
    ),
    (
        "31",
        "blind",
        24,
        1600,
        "planning",
        "外力后已经到达单向中转台。继续走到目标附近会掉下去，在台上起跳，保留空中修正。",
    ),
    (
        "07",
        "strict",
        3,
        1448,
        "planning",
        "末敌在当前层外侧，记录停留区与一次回退承诺，避免在两个相邻位置反复换向。",
    ),
    (
        "21",
        "testseen",
        6,
        792,
        "reachability",
        "实心层下穿请求得到起跳回执，走向可见边界后再尝试单向台。对照同种子的旧版成功路线。",
    ),
    (
        "09",
        "dev",
        8,
        2528,
        "reachability",
        "低处目标隔着实心台和侧壁，按下穿键却升高。先回退寻找另一条下降路径。",
    ),
    (
        "33",
        "blind",
        2,
        1256,
        "planning",
        "当前前方还有可跑距离，远敌不需要起跳返回高处。按第一可达边和后续落脚估计重新规划。",
    ),
]


def oldtasks():
    rows = csvread(PREV / "results/episodes.csv")
    return [
        (k, next(r for r in rows if r["phase"] == p and int(r["id"]) == i))
        for k, p, i, *_ in CASELIST
    ]


def windows():
    data = []
    for k, p, i, t, label, diagnosis in CASELIST:
        from inspectch import sample

        state = None
        command = None
        follow = []
        for j, s, d, e in sample(p, i):
            if j == t:
                state = s
                command = d
            if t <= j < t + 90:
                follow.append(e)
            if j >= t + 90:
                break
        assert command and command["t"] == t and state["map"].startswith(k + "(")
        z = state
        after = follow[-1]["state"]
        target = next((q for q in entities(z) if q["uid"] == command.get("slot")), None)
        data.append(
            dict(
                family=k,
                phase=p,
                case=i,
                t=t,
                category=label,
                hypothesis=diagnosis,
                nav=command["nav"],
                code=command["code"],
                input_mask=wire54(follow[0]["key"]),
                wire=follow[0]["state"]["held"],
                clip=z["motionClip"],
                ground=z["grounded"],
                dash_ready=z["dashReady"],
                jumps=z["airJumpCount"],
                x=z["footX"],
                y=z["footY"],
                rays=typed(z["rays"]),
                localSurface=typed(z["localSurface"]),
                goal=typed(target),
                receipts=typed(
                    [
                        (e["key"], e["state"]["held"], e["state"]["motionClip"], e["dash"])
                        for e in follow[:4]
                    ]
                ),
                loss=sum(e["loss"] for e in follow),
                dealt=sum(e["dealt"] for e in follow),
                end_x=after["footX"],
                end_y=after["footY"],
                observed=len(follow),
            )
        )
    csvout(LOG / "initial-windows.csv", data)
    return data


def rules():
    return dict(
        start="development and Gate I use the V5.6 combat entry only. Chapter protocol uses normal entry.",
        live="ordinary Skul, 100 HP, normal, novice off, no traits or equipment, existing passive telemetry. Never use a map, seed, planned inputs or future.",
        splits=dict(dev=DEV, regression=REST, candidates=HOLDOUT),
        verification="All assigned rows incl. technical and early loss. No redraw. Compare same seed and first-frame signatures. Track actual HP loss, recovery, cap gain, shields, overkill, unaccounted, 480 ticks with no progress.",
        progress="New hostile, attributable damage, new grounded region, reward or transition; report repeated patrol separately. Safety means touchdown with next 90 ticks and further progress. Truncated evidence unknown unless verified legal early exit.",
        room="No remaining active enemies, wave end, actual exit, confirmed key with prompt, alive on new room, 10 controllable ticks and same direction motion after an input. Chain requires attributable second room damage and natural resource continuity.",
        limits=LIMITS,
        primary={
            "historical": dict(required=5, n=6, death_limit=0),
            "fall": dict(n=9, required=4, per_map=1, families=HARD[:3]),
            "lower": dict(n=9, required=4, per_map=1, families=HARD[3:]),
            "untrained": dict(n=15, required=9, per_map=2, groups=3),
            "pair": dict(n=10, layouts=3, required=5, success_layouts=2),
        },
        paired="Frozen A and exactly one challenger. No fewer successes on untrained single and two-room sets, no more deaths on two-room set. Show manual stress 07 separately.",
        choose="Use only registered development data. Prefer candidates covering all 6 challenges, then balanced exits, all exits, fewer deaths, fewer long stalls, more fail-zero HP, less loss, lower latency. No winner on blind data.",
        stop="Complete each registered sample regardless of outcome. No training on sealed evaluation. On failure retain the original results and keep unrelated holdouts independent. Two unsuccessful revisions on one hypothesis trigger diagnosis and change of method.",
        chapter="First full run before final validation. Freeze weights, policy, options, budgets and all ten unscreened chapter seeds in advance. Require >=3/10 and >=2 distinct routes after verified tree encounter and entry with control. Stop immediately after control proof.",
    )


def cases(source, arm, need=1, label="dev"):
    return [
        dict(
            arm=arm,
            seed=int(seed),
            expected=family + "(Clone)",
            limit=3800,
            need=need,
            panel=label,
            name=label + "-" + str(i),
        )
        for i, (family, seed) in enumerate(source)
    ]


def block(name, arms, source, kind, reason, rngseed, need=1, label="dev", **opts):
    r = random.Random(rngseed)
    rows = [a for arm in arms for a in cases(source, arm, need, label)]
    r.shuffle(rows)
    freeze(name, rows, kind, reason, r, seed=rngseed, **opts)


def pilot(name, arm, only=None, seed=570017):
    source = [(k, r["seed"]) for k, r in oldtasks() if only is None or k in only.split(",")]
    block(
        name,
        [arm],
        source,
        "probe",
        "逐帧复现历史失败起点，以当前传感器中间目标检验可达性。开发证据，不作正式成绩。",
        seed,
    )


def available_seeds():
    busy = set(int(q["seed"]) for q in csvread(PREV / "results/episodes.csv"))
    for f in ORDER.glob("*.json"):
        z = read(f)
        if z["kind"] != "survey":
            busy.update(int(a["seed"]) for a in z["plan"])
    pools = defaultdict(list)
    for f in sorted(ORDER.glob("*.json")):
        if read(f)["kind"] != "survey":
            continue
        s = getdata(f.stem, False)
        if not s.get("finished"):
            continue
        check(s)
        for v in s["trials"]:
            if v["status"] == "seen" and v["seed"] not in busy:
                pools[v["map"].split("(")[0]].append(v["seed"])
                busy.add(v["seed"])
    for name in ("census", "census2"):
        for v in prior_trials(name):
            if v["status"] == "seen" and v["seed"] not in busy:
                pools[v["map"].split("(")[0]].append(v["seed"])
                busy.add(v["seed"])
    return pools


def select(pool, families, n=1):
    return [(k, pool[k].pop(0)) for k in families for _ in range(n)]


if __name__ == "__main__":
    if sys.argv[1] == "initial":
        seal(CONF / "gates.json", rules())
        windows()
    elif sys.argv[1] == "pilot":
        pilot(*sys.argv[2:])
    elif sys.argv[1] == "pools":
        print({k: len(v) for k, v in available_seeds().items()})
