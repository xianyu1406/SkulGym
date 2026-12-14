"""Register chapter trials. No route inspection, no seed lookup, no in-run retries."""

from basech import *
from grade import gates
from frozen import evidence as prior_success, model_identity, source_dependencies, draw


def passed(panel):
    meta = read(lockfile(panel))
    if meta["kind"] != "gate":
        raise ValueError("not a room test")
    data = getdata(panel)
    assert data["lock"] == sha(lockfile(panel))
    assert len(data["trials"]) == len(meta["plan"]) == 100
    directory = LOG / "results" / panel
    stamp = read(directory / "evidence.json")
    assert stamp["session"] == sha(batch(panel) / "session.json")
    verify(meta["files"])
    assert all(sha(directory / f) == v for f, v in stamp["files"].items())
    rows = csvread(directory / "episodes.csv")
    for row in rows:
        row["seed"] = int(row["seed"])
    verdict = gates(rows, meta["candidate"])
    if not verdict["passed"] or not read(directory / "gate.json")["passed"]:
        raise RuntimeError("stage one did not pass")
    return meta["candidate"]


def chapter(name, parent, count, seed, scope="explore", stop="", evidence=""):
    assert __debug__
    arm = passed(parent)
    rng = random.Random(int(seed))
    kind = {"explore": "chapter-dev", "boss": "boss-dev", "chapter": "chapter-eval"}[scope]
    entry = "entry" if scope != "boss" else "boss"
    if scope == "chapter":
        if int(count) != 10 or stop:
            raise ValueError("exactly ten blind trials, no voluntary early stop")
        if not evidence:
            raise RuntimeError("first whole run needed")
        source = LOG / "results" / evidence / "chapter-proof.json"
        first = read(source)
        assert (
            first["full"]
            and first["registry"] == sha(lockfile(evidence))
            and read(lockfile(evidence))["kind"] == "chapter-dev"
        )
        before = LOG / "versions" / evidence
        # Protect the policy and its observational and input interfaces.
        for q in (
            "chapter.py",
            "journey.py",
            "brain.py",
            "steer.py",
            "aerial.py",
            "terrain.py",
            "instant.py",
            "flight.py",
            "livech.py",
        ):
            assert sha(BASE / q) == sha(before / "calibration/ch1" / q)
        for f in CONF.iterdir():
            if f.is_file() and f.name != "chapter.json":
                assert sha(f) == sha(before / "configs/ch1" / f.name)
        old = read(before / "configs/ch1/chapter.json")
        now1 = read(CONF / "chapter.json")
        assert {k: v for k, v in old.items() if k != "budgets"} == {
            k: v for k, v in now1.items() if k != "budgets"
        }
    observer = scope == "boss" and stop in ("observe", "spacing", "dodge", "pilot")
    assert observer or stop in ("", "entry", "first")
    repeat = evidence if scope == "explore" and evidence else ""
    samples, allocation = draw(0 if repeat else int(count), rng)
    if repeat:
        prev = read(lockfile(repeat))
        assert (
            prev["kind"] in ("chapter-dev", "chapter-eval")
            and prev["entry"] == "entry"
            and int(count) == len(prev["plan"])
        )
        if prev["kind"] == "chapter-eval":
            # A completed unsuccessful roster is retired to development in full.
            # It remains part of the formal history and is never eligible for another blind run.
            assert int(count) == 10 and len(runs(repeat)) == 10 and not stop
            proof = read(LOG / "results" / repeat / "chapter-proof.json")
            assert (
                proof["registry"] == sha(lockfile(repeat))
                and proof["total"] == 10
                and not proof["passed"]
            )
        samples = [k["seed"] for k in prev["plan"]]
        allocation["kind"] = (
            "All previous starts re-opened as development only. They cannot be selected for any future blind cohort."
        )
        evidence = ""
    validation = prior_success(evidence) if scope == "chapter" else None
    rows = [
        dict(name=f"run-{i:02d}", seed=s, arm=arm, panel=kind, entry=entry, diagnostic_stop=stop)
        for i, s in enumerate(samples)
    ]
    if observer:
        if stop == "pilot":
            assert int(count) % 3 == 0
            treatments = ["observe", "spacing", "dodge"] * (int(count) // 3)
            random.Random(int(seed) + 3117).shuffle(treatments)
        else:
            treatments = [stop] * int(count)
        for r, control in zip(rows, treatments, strict=True):
            r["practice_control"] = control
    purpose = dict(
        explore="章节实机开发。第一章自然入口，无预筛，不允许读取未来路线。",
        boss="独立关底诊断。仅计算练习，不计完整通关。",
        chapter="冻结整章十局。全分配，不筛选起点，进入下一章验证输入后立即停止。",
    )
    freeze(
        name,
        rows,
        kind,
        purpose[scope]
        if not repeat
        else f"全批开发复测 {repeat}。同一批起点，从入口重开实时决策，保留全部失败，不用于正式分母。",
        rng,
        seed=int(seed),
        prior_gate=parent,
        gate_hash=sha(lockfile(parent)),
        entry=entry,
        skip_story=False,
        allocation=allocation,
        validation=validation,
        postcheck=dict(
            attribution=sha(BASE / "outledger.py"),
            witness=sha(BASE / "witness.py"),
            criterion="The original complete verdict must also have a verified checkout, target death and non-overlapping positive output for each required phase.",
        ),
        policy_sources=source_dependencies(BASE),
        networks=model_identity(CONF),
        first_run=evidence,
        development_recheck=repeat,
        arm=arm,
        config=read(CONF / "chapter.json"),
        evidence="Raw ticks including transitions. Only whole uninterrupted starts qualify, need two distinct routes across three successes in ten.",
    )


if __name__ == "__main__":
    chapter(*sys.argv[1:])
