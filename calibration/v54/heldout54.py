"""Held-out evaluation with counterfactual first target, component ablation, and a diagnostic return predictor."""

from training54 import *
from scale54 import leaders
from skulgym.tactics.arena import opponents
from torch import nn


def trials():
    config = read(CFG / "selected.json")
    best = np.asarray(config["selected"]["parameters"], np.float32)
    rows = [
        ("near", manual(), 1),
        ("nearest_live", manual(), 2),
        ("ranged", manual(), 3),
        ("manual", manual(), 0),
        ("tuned", best, 0),
    ]
    for q in config["per_seed"]:
        rows.append(
            (q["method"] + "-" + str(q["seed"]), np.asarray(q["parameters"], np.float32), 0)
        )
    for k, name in enumerate(NAMES[:9]):
        v = best.copy()
        v[k] = 0
        rows.append(("without-" + name, v, 0))
    v = best.copy()
    v[10:12] = 0
    rows.append(("no_hysteresis", v, 0))
    return rows


def test(out, dev):
    data = read(CFG / "independent.json")
    b = batch(data, dev)
    actor = load_actor(dev)
    cases = trials()
    r = Runner(3 * len(data), dev, actor, b)
    assert len(cases) % 3 == 0
    vals = np.concatenate(
        [
            r.run(b, [q[1] for q in cases[i : i + 3]], [q[2] for q in cases[i : i + 3]])
            for i in range(0, len(cases), 3)
        ]
    )
    rows = []
    detail = []
    for (name, theta, _), metrics in zip(cases, vals):
        q = dict(policy=name, **summary(metrics))
        rows.append(q)
        detail.extend(
            dict(policy=name, condition=i, group=data[i]["group"], **dict(zip(FIELDS, map(int, m))))
            for i, m in enumerate(metrics)
        )
        print(name, q["win"], q["clean"], q["loss"], q["p95"], q["switches"])
    csvout(out / "policies.csv", rows)
    csvout(out / "heldout.csv", detail)
    csvout(
        out / "worst.csv",
        sorted(
            [r for r in detail if r["policy"] == "tuned"],
            key=lambda q: (q["win"], -q["loss"], -q["frames"]),
        )[:20],
    )
    return rows


@torch.no_grad()
def forks(data, dev, all_four=False):
    if len(data) > 320 and not all_four:
        parts = [forks(data[i : i + 320], dev, False) for i in range(0, len(data), 320)]
        return tuple(torch.cat(q, 0) for q in zip(*parts))
    if all_four:
        data = [
            dict(q, actors=[dict(a, goal=1) for a in q["actors"]])
            for q in data
            if len(q["actors"]) == 4
        ]
    bank = batch(data, dev)
    env = Ground(bank, n=len(data), device=dev, horizon=720)
    obs, player, mask = opponents(env)
    theta = torch.tensor(manual(), device=dev).expand(len(data), -1)
    _, feature, _, _ = score(obs, player, mask & False, theta, torch)
    x = torch.cat(
        [
            feature[:, :3, :],
            obs[:, :3, [0, 1, 3, 4]] / torch.tensor([8.0, 4.0, 1.0, 60.0], device=dev),
        ],
        2,
    )
    actor = load_actor(dev)
    n = len(data)
    e = Ground(bank, n=n * 3, device=dev, horizon=720)
    idx = torch.arange(n, device=dev).repeat(3)
    e._reset(idx)
    params = theta.repeat(3, 1)
    modes = torch.ones(n * 3, device=dev, dtype=torch.long)
    first = torch.arange(3, device=dev).repeat_interleave(n)
    # Physical state, movement and RNG stay identical until the interventions.
    snapshot = e.save_state()
    e.load_state(snapshot)
    slot = e.engine.slots
    frames = []
    ms = []
    times = torch.zeros((n * 3, 4), device=dev, dtype=torch.long)
    cumulative = torch.zeros_like(times)
    post = torch.zeros_like(first)
    first_key = None
    for j in range(180):
        a, sw, w = policy(e, params, modes, actor, first)
        if first_key is None:
            first_key = a.clone()
        pre = e.time.clone()
        completed = e.deaths.clone()
        hp = e.harm.clone()
        _, _, _, m = e.advance(a)
        log = m["log"][:, :, 17:].view(3 * n, 4, 4, 12)
        for k in range(4):
            hp += log[:, k, :, 8].sum(1).int()
            kills = (log[:, k, :, 11] * e.engine.entities[:, :, 11]).sum(1)
            ix = torch.arange(1, 5, device=dev)[None]
            crossing = (completed[:, None] < ix) & (completed[:, None] + kills[:, None] >= ix)
            times = torch.where(crossing, pre[:, None] + k + 1, times)
            cumulative = torch.where(crossing, hp[:, None], cumulative)
            post += log[:, k, :, 8].sum(1) * (
                (times[:, 2] > 0) & (pre + k + 1 > times[:, 2]) & (pre + k + 1 <= times[:, 2] + 150)
            )
            completed += kills.int()
        if j == 15:
            short = e.harm.clone()
        if j % 20 == 19 and e.done.all():
            break
    result = (
        torch.stack(
            [
                first_key,
                short,
                times[:, 0],
                times[:, 2],
                times[:, 3],
                cumulative[:, 0],
                cumulative[:, 2],
                e.harm,
                post,
                e.deaths,
            ],
            1,
        )
        .view(3, n, -1)
        .transpose(0, 1)
    )
    return x, result


def fork_table(folder, dev):
    data = read(CFG / "independent.json")
    for flag, filename in [(False, "branches"), (True, "continuation")]:
        x, res = forks(data, dev, flag)
        arr = res.cpu().numpy()
        csvout(
            folder / (filename + ".csv"),
            [
                dict(
                    condition=i,
                    forced=j,
                    **dict(
                        zip(
                            "action loss64 first three four loss_first loss_three total post150 kills".split(),
                            map(int, v),
                        )
                    ),
                )
                for i, m in enumerate(arr)
                for j, v in enumerate(m)
            ],
        )
        np.savez_compressed(folder / (filename + ".npz"), x=x.cpu().numpy(), results=arr)


def model():
    return nn.Sequential(
        nn.Linear(13, 32), nn.Tanh(), nn.Linear(32, 24), nn.Tanh(), nn.Linear(24, 1)
    )


def train():
    torch.manual_seed(54174)
    path = OUT / "critic"
    path.mkdir(exist_ok=True)
    if list(path.iterdir()):
        raise RuntimeError("Refusing checkpoint overwrite")
    # Estimate relative branch return as an auxiliary layer, never add a target identity reward.
    net = model().cuda()
    opt = torch.optim.Adam(net.parameters(), lr=0.002)
    x, r = forks(
        [
            q
            for j in (0, 3, 5, 7, 8, 10, 13, 16, 19, 22, 25, 28)
            for q in read(CFG / f"gen-{j:02}.json")
        ],
        "cuda",
    )
    y, ref = forks(read(CFG / "validation.json"), "cuda")

    def cost(out):
        return out[:, :, 7].float() / 7 + out[:, :, 3] / 900 + (out[:, :, 3] == 0) * 12

    loss = cost(r)
    labels = loss - loss.mean(1, keepdim=True)
    checks = []
    for j in range(1, 241):
        ix = torch.randint(len(x), (256,), device="cuda")
        pred = net(x[ix]).squeeze(-1)
        diff = nn.functional.smooth_l1_loss(pred - pred.mean(1, keepdim=True), labels[ix])
        opt.zero_grad(set_to_none=True)
        diff.backward()
        opt.step()
        if j % 20 == 0:
            with torch.no_grad():
                pick = net(y).squeeze(-1).argmin(1)
                outcomes = cost(ref).gather(1, pick[:, None]).flatten()
            f = path / f"critic-{j:03}.pt"
            torch.save(
                dict(
                    state=net.state_dict(),
                    optimizer=opt.state_dict(),
                    rng=torch.cuda.get_rng_state(),
                    step=j,
                ),
                f,
            )
            checks.append(
                dict(
                    step=j, sha=sha(f), loss=float(diff.detach()), validation=float(outcomes.sum())
                )
            )
            csvout(path / "curve.csv", checks)
    best = min(checks, key=lambda r: r["validation"])
    net.load_state_dict(
        torch.load(path / f"critic-{best['step']:03d}.pt", weights_only=True)["state"]
    )
    torch.save(net.state_dict(), path / "critic.pt")
    write(
        path / "selection.json",
        dict(
            name="conditional branch-cost predictor, not used in live arms",
            samples=len(x),
            validation=len(y),
            selection=best,
        ),
    )


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        out = OUT / "simulation"
        out.mkdir(exist_ok=True)
        if not (OUT / "critic/critic.pt").exists():
            train()
        test(out, "cuda")
        fork_table(out, "cuda")
