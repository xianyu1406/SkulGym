"""Pre-register, select once on development, and form one complete 100-run pair panel."""

from protocol import *
from grade import report
from collections import defaultdict
from statistics import mean


def dev(name, seed, arms, n=1, extra=""):
    n = int(n)
    controllers = arms.split(",")
    assert len(set(controllers)) == len(controllers) >= 2 and all(
        k not in "ABCD" for k in controllers
    )
    pool = available_seeds()
    kinds = list(DEV) + ([k for k in extra.split(",") if k and k not in DEV] if extra else [])
    assert len(set(kinds)) == len(kinds)
    src = select(pool, kinds, n)
    block(
        name,
        controllers,
        src,
        "confirm",
        f"用{len(kinds)}个开发布局的独立自然起点选择一套可执行策略。先看两项困难组的覆盖，再看离房、死亡、停滞、失败记零生命及耗时。",
        int(seed),
        label="selection",
        lineup=controllers,
        families=kinds,
        episodes_per_map=n,
        criteria=rules()["choose"],
    )


def weights(folder):
    return {p.relative_to(folder).as_posix(): sha(p) for p in folder.glob("**/*.npz")}


def order(rows, alphabet):
    outcomes = []
    for key in alphabet:
        rr = [r for r in rows if r["arm"] == key]
        assert rr
        metrics = report(rr)
        covered = Counter(r["room"][:2] for r in rr if int(r["success"]))
        scores = [sum(covered[x] for x in h) for h in (HARD[:3], HARD[3:])]
        criteria = [
            sum(covered[a] > 0 for a in HARD),
            min(scores),
            metrics["success"],
            -metrics["death"],
            -metrics["technical"],
            -metrics["stall"],
            metrics["hp_zero"],
            -metrics["loss"],
            -sum(int(r["frames"]) if int(r["success"]) else 3800 for r in rr),
        ]
        outcomes.append(dict(arm=key, rank=criteria, passed=dict(covered), observations=metrics))
    return dict(choices=outcomes, winner=max(outcomes, key=lambda r: r["rank"])["arm"])


def pick(name):
    s = read(lockfile(name))
    assert s["kind"] == "confirm"
    result = LOG / "results" / name
    data = csvread(result / "episodes.csv")
    assert len(data) == len(s["plan"]) and getdata(name)["lock"] == sha(lockfile(name))
    for a, r in zip(s["plan"], data):
        assert a["seed"] == int(r["seed"]) and a["arm"] == r["arm"]
    expected = len(s.get("families", DEV)) * s["episodes_per_map"]
    counts = {k: {int(r["seed"]) for r in data if r["arm"] == k} for k in s["lineup"]}
    assert all(len(v) == expected and v == next(iter(counts.values())) for v in counts.values())
    chosen = order(data, s["lineup"])
    decision = dict(
        time=now(),
        selection=name,
        development=sha(lockfile(name)),
        episodes=sha(result / "episodes.csv"),
        **chosen,
    )
    target = result / "selection.json"
    if not target.exists():
        seal(target, decision)
    else:
        old = read(target)
        assert old == decision | dict(time=old["time"])
    print("Development ranking", [(v["arm"], v["rank"], v["passed"]) for v in chosen["choices"]])
    print("Selected", chosen["winner"])
    return chosen["winner"]


STRATA = REST + ("18", "31", "09", "21")


def panels(cohort, holdout=None):
    pool = available_seeds()
    history = [
        (k.replace("(Clone)", ""), seed) for seed, k in read(CFG / "cohorts.json")["regress"]
    ]
    loop = [(k, int(r["seed"])) for k, r in oldtasks() if k == "07"]
    hard = select(pool, HARD[:3], 3)
    lower = select(pool, HARD[3:], 3)
    novel = select(pool, holdout or HOLDOUT[cohort], 5)
    chain = select(pool, STRATA)
    sets = dict(historical=history, loop=loop, fall=hard, lower=lower, untrained=novel, pair=chain)
    assert len({k for r in sets.values() for _, k in r}) == 50
    return sets


def stable(parent):
    snapshot = LOG / "versions" / parent
    for f in (snapshot / "calibration/ch1").glob("*.py"):
        if f.name not in (
            "inspectch.py",
            "search.py",
            "kinematics.py",
            "selection.py",
            "protocol.py",
        ):
            assert sha(f) == sha(BASE / f.name), ("reselect after source change", f.name)
    for f in (snapshot / "configs/ch1").glob("*"):
        assert sha(f) == sha(CONF / f.name)
    assert weights(snapshot / "configs/ch1") == weights(CONF)
    verify(read(lockfile(parent))["files"])


def seen_before():
    dev = set()
    captured = set()
    for m in (LOG / "runs").glob("*/session.json"):
        s = read(m)
        if read(lockfile(s["phase"]))["kind"] == "survey":
            continue
        for q in s["trials"]:
            if q.get("map"):
                captured.add(q["map"])
                dev.add(q["map"])
            captured.update(k["map"] for k in q.get("loads", []))
            if q.get("frames") and q.get("need", 1) > 1:
                dev.update(k["map"] for k in q.get("loads", [])[: q["need"] - 1])
    return sorted(dev), sorted(captured)


def gate(name, devname, cohort, seed):
    stable(devname)
    chosen = pick(devname)
    from admission import eligible

    holdout, book = eligible(available_seeds())
    plan = panels(int(cohort), holdout)
    prior, loaded = seen_before()
    assert all(k + "(Clone)" not in prior for k in holdout)
    rng = random.Random(int(seed))
    seq = []
    # Do not inspect any outcome until the entire frozen panel is closed.
    for k, starts in plan.items():
        subset = [
            q for arm in ("A", chosen) for q in cases(starts, arm, 2 if k == "pair" else 1, k)
        ]
        rng.shuffle(subset)
        seq.extend(subset)
    assert len(seq) == 100
    path = LOG / "results" / devname / "selection.json"
    freeze(
        name,
        seq,
        "gate",
        "第一阶段全分配 100 局。候选和冻结 A 的同种子对照，完整执行所有组后才验收，不在批次中修改。",
        rng,
        seed=int(seed),
        candidate=chosen,
        selected_by=devname,
        decision=sha(path),
        realized=plan,
        prior=prior,
        loaded=loaded,
        cohort=int(cohort),
        exposure=book,
        segregation="Precommitted candidate order with no current task combat. Prefer no control-only handoff, then first remaining layout with 5 unused seeds. No outcome-dependent selection.",
        criteria=rules(),
    )


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "dev":
        dev(*sys.argv[2:])
    elif action == "pick":
        pick(sys.argv[2])
    elif action == "gate":
        gate(*sys.argv[2:])
    else:
        raise ValueError(action)
