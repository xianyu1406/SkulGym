"""Larger paired budget from the pilot checkpoint. Never train on validation labels."""

from training54 import *


def big(out):
    out.mkdir(exist_ok=True)
    d = OUT / "search"
    if not (out / "protocol.json").exists():
        write(
            out / "protocol.json",
            dict(
                registered=now(),
                generations=[10, 29],
                population=24,
                starts=64,
                draws=3,
                streams=SEEDS,
                score="unchanged lexicographic, validate all 30 leaders per method and seed, once. Synthetic independent test and live scores sealed off.",
                continuation=sha(d / "progress.json"),
            ),
        )
    genkeys = []
    for j in range(10, 30):
        p = CFG / f"gen-{j:02}.json"
        genkeys.append(p)
        if not p.exists():
            write(p, samples(variable(511, j), 64, 3))

    def bucket(q):
        return (
            q["face"],
            q["cd"],
            tuple(
                (round(a["x"] / 150), a["hp"] // 5, a["family"], a["phase"] // 4, a["face"])
                for a in q["actors"]
            ),
        )

    held = {bucket(q) for p in ("validation", "independent") for q in read(CFG / (p + ".json"))}
    assert not held.intersection(bucket(x) for p in genkeys for x in read(p))
    meta = read(out / "progress.json" if (out / "progress.json").exists() else d / "progress.json")
    states = {z: CMA(encode(manual())) for z in SEEDS}
    rnd = {z: np.random.default_rng(z) for z in SEEDS}
    for z in SEEDS:
        rnd[z].bit_generator.state = meta["rng"][str(z)]
        for name, v in meta["optim"][str(z)].items():
            setattr(states[z], name, np.array(v) if isinstance(v, list) else v)
    lo = load_actor("cuda")
    torch.cuda.reset_peak_memory_stats()
    e = Runner((POP * 2 + 1) * 192, "cuda", lo, batch(read(genkeys[0]), "cuda"))
    for j in range(meta["done"], 30):
        torch.cuda.synchronize()
        tic = time.perf_counter()
        bank = batch(read(CFG / f"gen-{j:02}.json"), "cuda")
        vec = []
        scores = []
        metrics = []
        for seed in SEEDS:
            z1 = encode(manual()) + rnd[seed].normal(size=(POP, 15)) * 1.25
            z2 = states[seed].draw(rnd[seed], POP)
            param = [decode(x) for x in np.vstack([z1, z2])] + [manual()]
            m = e.run(bank, param)
            for i in range(POP * 2):
                scores.append(
                    dict(
                        generation=j,
                        method="random" if i < POP else "cma",
                        seed=seed,
                        index=i % POP,
                        **mark(param[i], summary(m[i])),
                    )
                )
            order = sorted(range(POP), key=lambda i: rank(scores[-POP + i]), reverse=True)
            states[seed].adapt(z2[order])
            vec += param[:-1]
            metrics.extend(m[:-1])
        scores.append(
            dict(generation=j, method="manual", seed=0, index=0, **mark(manual(), summary(m[-1])))
        )
        metrics.append(m[-1])
        vec.append(manual())
        csvout(out / f"gen-{j:02}.csv", scores)
        np.savez_compressed(
            out / f"results-{j:02}.npz", metrics=np.asarray(metrics), params=np.asarray(vec)
        )
        torch.cuda.synchronize()
        state = dict(
            done=j + 1,
            elapsed=time.perf_counter() - tic,
            optim={
                k: {n: v.tolist() if isinstance(v, np.ndarray) else v for n, v in vars(c).items()}
                for k, c in states.items()
            },
            rng={k: g.bit_generator.state for k, g in rnd.items()},
            peak=torch.cuda.max_memory_allocated() / 2**20,
        )
        write(out / f"state-{j:02}.json", state)
        write(out / "progress.tmp", state)
        (out / "progress.tmp").replace(out / "progress.json")
        print(
            j,
            [
                (r["method"], r["win"], r["clean"], r["loss"])
                for r in [scores[-1], max(scores, key=rank)]
            ],
            state["elapsed"],
            flush=True,
        )
    del e
    choose_all(out, "cuda")


def leaders():
    items = []
    for j in range(30):
        root = OUT / ("search" if j < 10 else "extended")
        rows = csvread(root / f"gen-{j:02}.csv")
        for k in range(6):
            r = max(
                rows[k * POP : (k + 1) * POP],
                key=lambda x: rank({a: float(b) for a, b in x.items() if a != "method"}),
            )
            items.append(
                dict(
                    generation=j,
                    method=r["method"],
                    seed=int(r["seed"]),
                    index=int(r["index"]),
                    parameters=[float(r[n]) for n in NAMES],
                )
            )
    return items


def choose_all(out, device):
    b = batch(read(CFG / "validation.json"), device)
    lo = load_actor(device)
    params = leaders() + [
        dict(generation=-1, method="manual", seed=0, index=0, parameters=manual().tolist())
    ]
    e = Runner(48 * len(b[0]), device, lo, b)
    rows = []
    for i in range(0, len(params), 48):
        q = params[i : i + 48]
        a = e.run(b, [r["parameters"] for r in q] + [manual()] * (48 - len(q)))
        rows.extend([p | summary(v) for p, v in zip(q, a)])
    csvout(out / "validation.csv", rows)
    best = [
        max([q for q in rows if q["seed"] == z and q["method"] == m], key=rank)
        for m in ("random", "cma")
        for z in SEEDS
    ]
    result = dict(
        selected=max(best, key=rank),
        per_seed=best,
        manual=rows[-1],
        stop="fixed budget complete",
        fields=NAMES,
    )
    write(out / "selection.json", result)
    print("winner", result["selected"])


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        big(OUT / "extended")
