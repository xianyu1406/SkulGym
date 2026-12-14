"""Matched forks on a shared, physically randomized set of ground encounters."""

from common54 import *
from skulgym.tactics.arena import Ground, step, setup, load_actor, FIELDS, select, policy
from skulgym.tactics.utility import manual, NAMES, score
from skulgym.mob import take
from skulgym import layout as L
import torch, time

SEEDS = (5411, 5457, 5491)
GENERATIONS = 10
POP = 24


def samples(seed, n, draws):
    r = random.Random(seed)
    starts = []
    for i in range(n):
        family = i % 6
        side = r.choice([-1, 1])
        mixed = family != 5
        actors = []
        for j in range(4):
            typ = 3 if j == 2 and mixed else (1 if family == 5 else 2)
            x = side * r.randint(750, 4400)
            if family == 0:
                x = side * r.randint(2200, 5800)
            if typ == 3:
                x = side * r.randint(1900, 8100)
            if j == 1 and family in (1, 3, 5):
                x = -x
            if family == 2 and j == 2:
                x = -side * r.randint(750, 3000)
            if j == 3:
                x = side * r.randint(4500, 7800)
            hp = {1: 41, 2: 31, 3: 21}[typ]
            if family == 3 and j == 0:
                hp = r.randint(3, 12)
            if r.random() < 0.22:
                hp = r.randint(min(4, hp), hp)
            phase = 0
            if typ == 3 and family in (1, 2, 4):
                phase = r.randint(9, 56)
            if abs(x) < 2100 and typ != 3 and r.random() < 0.55:
                phase = r.randint(4, 42)
            if j == 3 and family not in (3, 4, 5):
                continue
            actors.append(
                dict(
                    id=j + 1,
                    x=x,
                    phase=phase,
                    instance=int(phase > 0),
                    hp=hp,
                    family=typ,
                    goal=int(j < 3),
                )
            )
        cd = r.choice([0, 0, 0, 8, 20, 38]) if family != 4 else r.randint(12, 39)
        face = r.choice([-1, 1])
        for rep in range(draws):
            foes = []
            for q in actors:
                age = max(1, q["phase"] + r.randrange(-2, 3)) if q["phase"] else 0
                u = q["x"] + r.randint(-180, 180)
                foes.append(
                    q
                    | dict(
                        x=u,
                        phase=age,
                        face=(1 if u < 0 else -1) * (-1 if r.random() < 0.08 else 1),
                        damage=r.randint(5, 9),
                        speed=r.randint(48, 64),
                        wind=(60 if q["family"] == 3 else 45) + r.randint(-1, 1),
                        delay=0 if age else r.randrange(0, 12),
                    )
                )
            starts.append(
                dict(
                    actors=foes,
                    rng=r.randint(1, 98675),
                    bounds=[-9500, 9500],
                    face=face,
                    cd=cd,
                    program=i,
                    rep=rep,
                    group=family,
                )
            )
    return starts


def batch(cases, dev, backend="warp"):
    s, w, p = setup(cases, dev, backend)
    s[:, L.FACE] = s[:, L.INTENT] = torch.tensor([q["face"] for q in cases], device=dev)
    s[:, L.DCD] = torch.tensor([q["cd"] for q in cases], device=dev)
    return s, w, p


def decode(z):
    w = np.exp(z[:9] - np.max(z[:9]))
    u = 1 / (1 + np.exp(-np.clip(z[9:], -8, 8)))
    return np.r_[
        w / w.sum(), 24 + 96 * u[0], 0.19 * u[1], np.rint(u[2] * 4), 0.1 + 0.9 * u[3:]
    ].astype(np.float32)


def encode(theta):
    v = np.r_[(theta[9] - 24) / 96, theta[10] / 0.19, theta[11] / 4, (theta[12:] - 0.1) / 0.9]
    v = np.clip(v, 0.04, 0.96)
    return np.r_[np.log(theta[:9]), np.log(v / (1 - v))].astype(float)


class CMA:
    """Full-covariance positive recombination with conjugate evolution paths."""

    def __init__(self, mean):
        self.mean = mean.copy()
        n = len(mean)
        self.sigma = 0.78
        self.C = np.eye(n)
        self.pc = np.zeros(n)
        self.ps = np.zeros(n)
        self.g = 0

    def draw(self, rng, n):
        eigen, Q = np.linalg.eigh(self.C)
        D = np.maximum(eigen, 1e-12) ** 0.5
        return self.mean + self.sigma * ((rng.standard_normal((n, len(D))) * D) @ Q.T)

    def adapt(self, ordered):
        n = len(self.mean)
        mu = len(ordered) // 2
        w = np.log(mu + 0.5) - np.log(np.arange(mu) + 1)
        w /= w.sum()
        eff = 1 / (w @ w)
        cc = (4 + eff / n) / (n + 4 + 2 * eff / n)
        cs = (eff + 2) / (n + eff + 5)
        c1 = 2 / ((n + 1.3) ** 2 + eff)
        cmu = min(1 - c1, 2 * (eff - 2 + 1 / eff) / ((n + 2) ** 2 + eff))
        damp = 1 + 2 * max(0, math.sqrt((eff - 1) / (n + 1)) - 1) + cs
        ex = math.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))
        step = (ordered[:mu] - self.mean) / self.sigma
        delta = w @ step
        d, q = np.linalg.eigh(self.C)
        inverse = (q * (np.maximum(d, 1e-12) ** -0.5)) @ q.T
        self.ps = (1 - cs) * self.ps + math.sqrt(cs * (2 - cs) * eff) * (inverse @ delta)
        self.g += 1
        active = np.linalg.norm(self.ps) / (
            ex * math.sqrt(1 - (1 - cs) ** (2 * self.g))
        ) < 1.4 + 2 / (n + 1)
        self.pc = (1 - cc) * self.pc + active * math.sqrt(cc * (2 - cc) * eff) * delta
        self.C = (
            (1 - c1 - cmu) * self.C
            + c1 * (np.outer(self.pc, self.pc) + (not active) * cc * (2 - cc) * self.C)
            + cmu * (step.T * w) @ step
        )
        self.C = 0.5 * (self.C + self.C.T)
        self.mean += self.sigma * delta
        self.sigma = np.clip(
            self.sigma * math.exp(cs / damp * (np.linalg.norm(self.ps) / ex - 1)), 0.12, 2.5
        )


class Runner:
    def __init__(self, n, device, actor, bank, horizon=480, graph=True):
        self.device = device
        self.n = n
        self.e = Ground(bank, n, device=device, horizon=horizon)
        self.actor = actor
        self.w = torch.empty(n, 15, device=device)
        self.w.copy_(torch.tensor(manual(), device=device))
        self.mode = torch.zeros(n, device=device, dtype=torch.long)
        self.force = torch.full((n,), -1, device=device, dtype=torch.long)
        self.out = torch.zeros(n, len(FIELDS), device=device, dtype=torch.long)
        self.graph = None
        if graph and device == "cuda":
            for _ in range(3):
                self.tick()
            self.graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(self.graph, stream=torch.cuda.current_stream()):
                self.tick()

    def tick(self):
        self.out.add_(step(self.e, self.actor, self.w, self.mode, self.force))

    @torch.no_grad()
    def run(self, b, parameters, controls=None, first=None):
        width = len(b[0])
        assert self.n == len(parameters) * width
        self.e.bank = b
        ix = torch.arange(self.n, device=self.device) % width
        self.e._reset(ix)
        self.w.copy_(
            torch.as_tensor(
                np.asarray(parameters), device=self.device, dtype=torch.float32
            ).repeat_interleave(width, 0)
        )
        self.mode.zero_()
        self.force.fill_(-1)
        if controls is not None:
            self.mode.copy_(torch.tensor(controls, device=self.device).repeat_interleave(width))
        if first is not None:
            self.force.copy_(torch.tensor(first, device=self.device).repeat_interleave(width))
        self.out.zero_()
        for j in range(self.e.horizon // 4):
            if self.graph:
                self.graph.replay()
            else:
                self.tick()
            if j % 16 == 15 and self.e.done.all():
                break
        return self.out.view(len(parameters), width, -1).cpu().numpy()


def summary(out):
    stats = dict(zip(FIELDS, map(int, out.sum(0))))
    stats.update(
        n=len(out),
        p95=float(np.percentile(out[:, 3], 95)),
        tail=float(np.percentile(out[:, 2], 95)),
        worst=int(out[:, 2].max()),
    )
    return stats


def rank(r):
    price = (
        r["frames"]
        + 6 * r["miss"]
        + 2 * r["request"]
        + 5 * r["rejected"]
        + 2 * r["switches"]
        + 0.08 * r["idle"]
    )
    return r["win"], r["clean"], -r["loss"], -r["tail"], -r["worst"], -r["p95"], -price


def variable(seed, j):
    return 540000 + seed * 31 + j * 1741


def mark(theta, stats):
    return dict(zip(NAMES, map(float, theta))) | stats


def design():
    if (CFG / "search.json").exists():
        raise FileExistsError
    prior = set()
    for part, seed, n, d in [
        ("validation", 3481031, 64, 3),
        ("independent", 5539204, 90, 3),
        *[(f"gen-{j:02}", variable(511, j), 32, 2) for j in range(GENERATIONS)],
    ]:
        data = samples(seed, n, d)
        for q in data:
            state = (
                q["face"],
                q["cd"],
                tuple(
                    (round(a["x"] / 150), a["hp"] // 5, a["family"], a["phase"] // 4, a["face"])
                    for a in q["actors"]
                ),
            )
            # Move one actor by a sub-step in the perturbation band when a
            # quantized start of a previous draw would be duplicated.
            for attempt in range(1, 21):
                if state not in prior:
                    break
                a = q["actors"][0]
                a["x"] += 160 if a["x"] < 8000 else -320
                state = (
                    q["face"],
                    q["cd"],
                    tuple(
                        (round(a["x"] / 150), a["hp"] // 5, a["family"], a["phase"] // 4, a["face"])
                        for a in q["actors"]
                    ),
                )
                q["resample"] = attempt
            assert state not in prior
            prior.add(state)
        write(CFG / (part + ".json"), data)
    write(
        CFG / "search.json",
        dict(
            registered=now(),
            seeds=SEEDS,
            budget=GENERATIONS,
            population=POP,
            starts=32,
            draws=2,
            validation=192,
            test=270,
            rules="Each candidate shares the same initial snapshot and RNG, both algorithms and all seeds. Rotate independent train banks every generation. Lexicographic completion, clean, loss, p95 and worst damage, then p95 time and joint costs. No target-specific reward.",
        ),
    )


def search():
    out = OUT / "search"
    out.mkdir(exist_ok=True)
    if not (CFG / "search.json").exists():
        design()
    dev = "cuda"
    torch.manual_seed(54101)
    torch.cuda.reset_peak_memory_stats()
    actor = load_actor(dev)
    center = encode(manual())
    cmas = {s: CMA(center) for s in SEEDS}
    rngs = {s: np.random.default_rng(s) for s in SEEDS}
    start = 0
    # Resume only the local numeric state written by this run; never deserialize external objects.
    last = out / "progress.json"
    if last.exists():
        state = read(last)
        start = state["done"]
        for seed in SEEDS:
            z = state["rng"][str(seed)]
            rngs[seed].bit_generator.state = z
            for name, v in state["optim"][str(seed)].items():
                setattr(cmas[seed], name, np.array(v) if type(v) == list else v)
    test = read(CFG / "gen-00.json")
    runner = Runner((2 * POP * len(SEEDS) + 1) * len(test), dev, actor, batch(test, dev))
    for j in range(start, GENERATIONS):
        torch.cuda.synchronize()
        tic = time.perf_counter()
        b = batch(read(CFG / f"gen-{j:02}.json"), dev)
        params = []
        groups = []
        for s in SEEDS:
            for method in ("random", "cma"):
                z = (
                    center + rngs[s].normal(size=(POP, 15)) * 1.25
                    if method == "random"
                    else cmas[s].draw(rngs[s], POP)
                )
                groups.append((s, method, z))
                params.extend(decode(v) for v in z)
        params.append(manual())
        data = runner.run(b, params)
        detail = []
        leaders = []
        for k, (seed, method, z) in enumerate(groups):
            sub = []
            for idx in range(POP):
                offset = k * POP + idx
                sub.append(
                    dict(
                        generation=j,
                        method=method,
                        seed=seed,
                        index=idx,
                        **mark(params[offset], summary(data[offset])),
                    )
                )
            order = sorted(range(POP), key=lambda u: rank(sub[u]), reverse=True)
            if method == "cma":
                cmas[seed].adapt(z[order])
            detail.extend(sub)
            leaders.append(sub[order[0]])
        detail.append(
            dict(
                generation=j,
                method="manual",
                seed=0,
                index=0,
                **mark(params[-1], summary(data[-1])),
            )
        )
        csvout(out / f"gen-{j:02}.csv", detail)
        np.savez_compressed(out / f"results-{j:02}.npz", metrics=data, params=np.asarray(params))
        torch.cuda.synchronize()
        checkpoint = dict(
            done=j + 1,
            elapsed=time.perf_counter() - tic,
            optim={
                k: {n: v.tolist() if isinstance(v, np.ndarray) else v for n, v in vars(c).items()}
                for k, c in cmas.items()
            },
            rng={k: g.bit_generator.state for k, g in rngs.items()},
            peak=torch.cuda.max_memory_allocated() / 2**20,
        )
        write(out / f"state-{j:02}.json", checkpoint)
        tmp = out / "progress.tmp"
        write(tmp, checkpoint)
        tmp.replace(last)
        print(
            j,
            [r["clean"] for r in leaders],
            detail[-1]["clean"],
            round(checkpoint["elapsed"], 2),
            flush=True,
        )
    validate(out, dev, actor)


def front(out):
    best = []
    for j in range(GENERATIONS):
        q = csvread(out / f"gen-{j:02}.csv")
        for z in SEEDS:
            for method in ("random", "cma"):
                t = [row for row in q if int(row["seed"]) == z and row["method"] == method]
                r = max(t, key=lambda x: rank({k: float(v) for k, v in x.items() if k != "method"}))
                best.append(
                    dict(
                        generation=j,
                        method=method,
                        seed=z,
                        index=int(r["index"]),
                        parameters=[float(r[k]) for k in NAMES],
                    )
                )
    return best


def validate(out, dev, actor):
    b = batch(read(CFG / "validation.json"), dev)
    params = front(OUT / "search") + [
        dict(generation=-1, method="manual", seed=0, index=0, parameters=manual().tolist())
    ]
    data = Runner(len(params) * len(b[0]), dev, actor, b).run(b, [x["parameters"] for x in params])
    scored = [x | summary(z) for x, z in zip(params, data, strict=True)]
    csvout(out / "validation.csv", scored)
    best = max([q for q in scored if q["method"] != "manual"], key=rank)
    leaders = [
        max([r for r in scored if r["method"] == method and r["seed"] == seed], key=rank)
        for method in ("random", "cma")
        for seed in SEEDS
    ]
    write(
        out / "selection.json",
        dict(
            selected=best,
            per_seed=leaders,
            manual=scored[-1],
            stop="fixed budget completed",
            fields=NAMES,
        ),
    )
    print("best validated", best, flush=True)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        search()
