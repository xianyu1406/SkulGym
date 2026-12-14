"""Sealed random draws and entire-cohort retries. No in-episode resets."""

from basech import *
import ast


def selection():
    p = read(LOG / "origin.json")
    verify(p["source"])
    assert p["release"]["passed"]
    return p


def declare(name, dist, n, key, reason):
    selection()
    assert not lockfile(name).exists()
    rng = random.Random(int(key))
    start = rng.getstate()
    used = existing()
    if dist in ("fresh", "framing"):
        assert dist != "framing" or int(n) == 1
        seeds = new_seeds(int(n), rng)
    elif dist == "reference":
        refs = read(ROOT / "reports-ch1/results/chap17/steps.json")
        seeds = [r["seed"] for r in refs if r["full"]]
        assert len(seeds) == 4
    elif dist == "errors":
        chapter = read(ROOT / "reports-ch1/results/final02/steps.json")
        baseline = runs("n01")
        bad = [r["seed"] for r in chapter if r["status"] == "combat_timeout"]
        failed = [r["seed"] for r in baseline if len(r.get("chapters", [])) > 1]
        seeds = failed[:1] + bad + failed[1:]
    elif dist.startswith("paired-"):
        # A diagnostic development batch is never reported as evaluation.
        # Full rematches are natural restarts; no saved game state.
        _, src, ids = dist.split("-")
        completed = runs(src)
        fixed = [completed[int(i)]["seed"] for i in ids.split(",")]
        assert len(fixed) <= int(n)
        seeds = fixed + new_seeds(int(n) - len(fixed), rng)
    elif dist.startswith("repeat-"):
        source = dist[7:]
        data = runs(source)
        assert len(data) == len(read(lockfile(source))["plan"])
        seeds = [v["seed"] for v in data]
    else:
        raise ValueError(dist)
    assert len(seeds) == int(n) and len(set(seeds)) == len(seeds)
    plan = [
        dict(
            seed=s,
            panel="chapter-dev",
            entry="entry",
            arm="climbguard",
            diagnostic_stop="first" if dist == "framing" else "",
            name="continuous",
        )
        for s in seeds
    ]
    for p in BASE.glob("*.py"):
        ast.parse(p.read_text(encoding="utf8"))
    files = [
        BASE / "build-sensors.ps1",
        *sorted((BASE / "observer/bin").glob("*.cs")),
        BASE / "observer/bin/SkulGym.dll",
    ]
    assert all(p.exists() for p in files)
    if dist == "framing":
        plan[0]["panel"] = "video-check"
    freeze(
        name,
        plan,
        "chapter-dev",
        reason,
        rng,
        extras=files,
        observer=sha(files[-1]),
        movie=None,
        execution="headless",
        entry="entry",
        skip_story=False,
        mode="normal",
        seed=int(key),
        starting_rng=start,
        prior=sorted(used),
        sample=dist,
        config=read(CONF / "chapter.json"),
        options=read(CONF / "interventions.json"),
        version=read(LOG / "origin.json")["base"],
        standard="one episode, declared before launch, no prospective rerolls. Known developmental repeats and fresh evaluation reported separately.",
    )


if __name__ == "__main__":
    declare(*sys.argv[1:])
