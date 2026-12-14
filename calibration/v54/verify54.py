"""Rebuild from raw sensor streams, sealed inputs, optimization forks and saved parameters."""

from common54 import *
import zipfile, ast, time, argparse
from tables54 import reports
from scale54 import *
from heldout54 import fork_table, model
from evaluate54 import test
from viewer54 import render
from profiles54 import build
from freeze54 import choose, take_cases, A, B
from protocol54 import plans
from post54 import assignments


def check_file(a, b):
    if a.suffix == ".gz":
        with gzip.open(a) as x, gzip.open(b) as y:
            while True:
                data = x.read(1 << 18)
                other = y.read(1 << 18)
                assert data == other, a
                if not data:
                    break
    else:
        assert sha(a) == sha(b), a


def sources():
    old = read(OUT / "v53-snapshot.json")
    assert len(old) == 7654
    verify(old)
    with zipfile.ZipFile(OUT / "SkulGym-V5.4-Kickoff.zip") as z:
        for p in (OUT / "review").glob("*.csv"):
            assert z.read("V53-review/" + p.name) == p.read_bytes()
    for p in OUT.glob("*-lock.json"):
        verify(read(p)["files"])
    for p in OUT.glob("*/session.json"):
        m = read(p)
        check(m)
        for r in m["trials"]:
            assert sha(p.parent / r["file"]) == r["sha256"]
    print("previous archive, supplied review, session protections and all hashes agree", flush=True)


def search_proof(dest, dev):
    old = read(CFG / "search.json")
    assert old["seeds"] == list(SEEDS)
    seen = {}
    for part in ("validation", "independent", *[f"gen-{j:02}" for j in range(30)]):
        for c in read(CFG / (part + ".json")):
            k = (
                c["face"],
                c["cd"],
                tuple(
                    (round(a["x"] / 150), a["hp"] // 5, a["family"], a["phase"] // 4, a["face"])
                    for a in c["actors"]
                ),
            )
            label = "train" if part.startswith("gen") else part
            assert seen.setdefault(k, label) == label
    cmas = {s: CMA(encode(manual())) for s in SEEDS}
    rng = {s: np.random.default_rng(s) for s in SEEDS}
    rounds = 0
    recorded = 0
    actor = load_actor(dev)
    cache = {}
    for j in range(30):
        folder = OUT / ("search" if j < 10 else "extended")
        stats = csvread(folder / f"gen-{j:02}.csv")
        data = read(CFG / f"gen-{j:02}.json")
        with np.load(folder / f"results-{j:02}.npz") as saved:
            params = saved["params"]
            metrics = saved["metrics"]
        assert metrics.shape == (145, len(data), len(FIELDS))
        assert len(stats) == 145
        for idx, v in enumerate(stats):
            assert all(float(v[k]) == x for k, x in summary(metrics[idx]).items())
            np.testing.assert_allclose(
                params[idx], [float(v[k]) for k in NAMES], rtol=1e-6, atol=1e-8
            )
        state = read(folder / f"state-{j:02}.json")
        for k, seed in enumerate(SEEDS):
            first = k * 48
            a = encode(manual()) + rng[seed].normal(size=(POP, 15)) * 1.25
            z = cmas[seed].draw(rng[seed], POP)
            np.testing.assert_allclose(
                params[first : first + 48],
                [decode(v) for v in np.vstack([a, z])],
                rtol=2.0e-5,
                atol=2.0e-6,
            )
            order = sorted(
                range(24), key=lambda idx: rank(summary(metrics[first + POP + idx])), reverse=True
            )
            cmas[seed].adapt(z[order])
            for name, v in vars(cmas[seed]).items():
                np.testing.assert_allclose(
                    v, state["optim"][str(seed)][name], rtol=1.0e-6, atol=1.0e-7
                )
        if dev == "cuda":
            b = batch(data, dev)
            if len(data) not in cache:
                cache[len(data)] = Runner(29 * len(data), dev, actor, b)
            runner = cache[len(data)]
            for block in range(0, len(params), 29):
                np.testing.assert_array_equal(
                    runner.run(b, params[block : block + 29]), metrics[block : block + 29]
                )
        rounds += 144
        recorded += len(data) * 144
        if j % 5 == 4:
            print("search checked", rounds, recorded, flush=True)
    assert read(CFG / "selected.json") == read(OUT / "extended/selection.json")
    xs = leaders()
    chosen = read(CFG / "selected.json")["selected"]
    pool = csvread(OUT / "extended/validation.csv")
    winner = max(
        pool[:-1],
        key=lambda r: rank(
            {k: float(v) for k, v in r.items() if k not in ("method", "parameters")}
        ),
    )
    assert ast.literal_eval(winner["parameters"]) == chosen["parameters"]
    assert len(xs) == len(pool) - 1 == 180
    if dev == "cuda":
        choose_all(dest, dev)
        check_file(OUT / "extended/validation.csv", dest / "validation.csv")
        check_file(OUT / "extended/selection.json", dest / "selection.json")
    print("CMA state, paired random controls and selection verified", flush=True)
    for p in csvread(OUT / "critic/curve.csv"):
        assert sha(OUT / "critic" / ("critic-%03d.pt" % int(p["step"]))) == p["sha"]
    selected = read(OUT / "critic/selection.json")["selection"]
    s = torch.load(
        OUT / "critic" / ("critic-%03d.pt" % selected["step"]),
        map_location="cpu",
        weights_only=True,
    )["state"]
    chosen_net = torch.load(OUT / "critic/critic.pt", map_location="cpu", weights_only=True)
    for k, w in s.items():
        assert torch.equal(w, chosen_net[k])
    from units54 import sim_units

    with sim_units(dev):
        test(dest, dev)
        fork_table(dest, dev)
    for p in ("policies", "heldout", "worst", "branches", "continuation"):
        check_file(OUT / "simulation" / (p + ".csv"), dest / (p + ".csv"))
    for p in ("branches", "continuation"):
        with np.load(dest / (p + ".npz")) as a, np.load(OUT / "simulation" / (p + ".npz")) as b:
            np.testing.assert_array_equal(a["results"], b["results"])
            np.testing.assert_array_equal(a["x"], b["x"])
    print("held-out cases, three alternative initial targets and continuation verified", flush=True)


def run(dev, section):
    assert __debug__
    torch.set_num_threads(2)
    dest = OUT / ("recomputed-" + dev)
    dest.mkdir(exist_ok=True)
    sources()
    build(dest)
    for name in ("enemies.json", "measurements.csv", "attacks.csv"):
        check_file(CFG / name, dest / name)
    eligible = choose(dest)
    check_file(OUT / "eligibility.csv", dest / "eligibility.csv")
    for lab, groups in [("A", A), ("B", B)]:
        assert take_cases(eligible, lab, groups) == read(CFG / (lab + ".json"))
    for phase, plan in zip(("B", "C", "D"), plans()):
        assert plan == read(OUT / (phase + "-order.json"))
    assert assignments() == read(OUT / "X-order.json")
    if section in ("all", "search"):
        search_proof(dest, dev)
    if section == "search":
        return
    labels = read(OUT / "panels.json")
    reports(dest, labels)
    from extra_metrics54 import diagnostic

    diagnostic(dest)
    from auxiliary54 import edges, diagnostic as diagnostic_critic

    edges(dest)
    if section == "all":
        diagnostic_critic(dest)
        for f in ("variation.csv", "critic-eval.csv"):
            check_file(OUT / "simulation" / f, dest / f)
    from audit54 import audit

    audit(dest)
    render(dest, labels)
    for p in (OUT / "results").iterdir():
        if p.suffix in (".csv", ".html", ".gz"):
            check_file(p, dest / p.name)
    print("Every score, event comparison and replay matched.", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--section", choices=["all", "search", "trials"], default="all")
    args = p.parse_args()
    if args.device == "cuda":
        with torch.cuda.stream(torch.cuda.Stream()):
            run("cuda", args.section)
    else:
        run("cpu", args.section)
