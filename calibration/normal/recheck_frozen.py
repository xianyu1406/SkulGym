"""Allocate previously unseen natural starts against an exact frozen policy.
No launch, reset, outcome grading, or mutable controller reads happen here.
"""

from basech import *
import argparse


def digest_map(name):
    src = LOG / "versions" / name
    spec = read(lockfile(name))
    cfg = {}
    for key, h in spec["files"].items():
        f = (ROOT / key).resolve()
        assert f.is_relative_to(ROOT) and not f.is_symlink() and sha(f) == h
        if f.is_relative_to(src):
            cfg[f.relative_to(src).as_posix()] = h
    assert all(
        k in cfg
        for k in [
            "calibration/normal/chapter.py",
            "calibration/normal/livech.py",
            "calibration/normal/observer/bin/SkulGym.dll",
            "configs/normal/interventions.json",
        ]
    )
    return cfg


def source_checks(name, idx, accepted):
    rows = runs(name)
    src = read(lockfile(name))
    assert src["mode"] == "normal" and src["entry"] == "entry" and not src["skip_story"]
    assert src["execution"] == "headless" and not src["movie"]
    verify(src["dependencies"])
    v = rows[idx]
    assert v["id"] == idx and not v.get("diagnostic_stop")
    assert all(t["entry"] == "entry" and not t.get("diagnostic_stop") for t in rows)
    mark = LOG / "milestones" / accepted / "evidence.json"
    assert mark.resolve().is_relative_to(LOG / "milestones")
    result = read(mark)
    assert (
        result["batch"] == name
        and result["index"] == idx
        and result["run_hash"] == sha(lockfile(name))
    )
    assert result["assessment"]["victory"] and v["status"] == "ending_candidate"
    verify(result["files"])
    assert result["decision_check"]["entire"] and result["decision_check"]["redacted"]
    assert result["assessment"]["sha"] == v["sha256"] == sha(batch(name) / v["file"])
    return src, v, mark


def declare(name, source, idx, key, examples, seed, role):
    assert (
        name != source
        and not lockfile(name).exists()
        and not batch(name).exists()
        and examples >= 1
    )
    assert not (LOG / "versions" / name).exists()
    spec, win, accepted = source_checks(source, idx, key)
    cfg = digest_map(source)
    frozen = LOG / "versions" / source
    paths = LOG / "versions" / name
    used = existing()
    rng = random.Random(seed)
    state = rng.getstate()
    allocation = new_seeds(examples, rng)
    assert len(allocation) == len(set(allocation)) == examples and not set(allocation) & used
    plan = [
        dict(
            seed=k,
            panel="chapter-eval",
            entry="entry",
            arm=win["arm"],
            diagnostic_stop="",
            name="continuous",
        )
        for k in allocation
    ]
    files = {}
    for k, h in spec["files"].items():
        p = ROOT / k
        if p.is_relative_to(frozen):
            dest = paths / p.relative_to(frozen)
            dest.parent.mkdir(exist_ok=True, parents=True)
            assert not dest.exists()
            shutil.copyfile(p, dest)
            assert sha(dest) == h
            k = dest.relative_to(ROOT).as_posix()
        files[k] = h
    assert len(files) == len(spec["files"])
    reason = "冻结普通模式通关控制器，使用封存后随机生成的此前未见起点；报告全部结果，失败和技术异常均计入分母。"
    q = spec | dict(
        name=name,
        time=now(),
        kind="chapter-eval",
        reason=reason,
        plan=plan,
        prior=sorted(used),
        sample="fresh",
        seed=seed,
        starting_rng=state,
        rng_after=rng.getstate(),
        files=files,
        signature=hashlib.sha256(typed(files).encode()).hexdigest(),
        verified_source=dict(
            name=source,
            index=idx,
            signature=spec["signature"],
            raw=win["sha256"],
            proof=sha(accepted),
            tag=key,
            role=role,
            relative_manifest=hashlib.sha256(typed(cfg).encode()).hexdigest(),
        ),
    )
    seal(lockfile(name), q)
    assert digest_map(name) == cfg
    note(name, "registered", reason, 0, len(plan), cue(name), lock=sha(lockfile(name)))
    print("sealed", name, sha(lockfile(name)), examples, "fresh, frozen from", source)


if __name__ == "__main__":
    assert __debug__
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("source")
    p.add_argument("index", type=int)
    p.add_argument("evidence")
    p.add_argument("count", type=int)
    p.add_argument("seed", type=int)
    p.add_argument("--role", choices=["first_replication", "stability"], required=True)
    a = p.parse_args()
    declare(a.name, a.source, a.index, a.evidence, a.count, a.seed, a.role)
