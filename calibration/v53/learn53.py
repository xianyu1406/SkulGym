"""Small-budget physically closed-loop correction, no game data in the optimizer."""

from world53 import *
from skulgym.volley.policy import rule, resolve
import time
from torch.nn import functional as F
from skulgym.mob import take


def generate(n, split, device):
    """Independent, stratified synthetic engagement snapshots. A sampler may choose
    non-colliding paths; no target label or time offset is communicated to the net."""
    seed = {"train": 531912, "val": 534291, "test": 535678}[split]
    g = torch.Generator(device=device).manual_seed(seed)

    def rand(low, high, k=1):
        return torch.randint(low, high, (n, k), device=device, generator=g, dtype=torch.int32)

    e = Volley(
        setup(
            [
                dict(
                    origin=12000,
                    bounds=[-7636, 7769],
                    actors=[dict(id=i + 1, x=2500 + i * 1000, goal=int(i < 3)) for i in range(4)],
                )
            ],
            device,
            cap=4,
        ),
        device,
        n=n,
    )
    s, w, a = e.engine.s, e.engine.w, e.engine.entities
    x = rand(5000, 19100).flatten()
    s[:, L.X] = x
    sign = rand(0, 2).flatten() * 2 - 1
    s[:, L.FACE] = s[:, L.INTENT] = s[:, L.LOCK_DIR] = sign
    s[:, L.RNG] = rand(1, 98991).flatten()
    s[:, L.DCD] = torch.where(rand(0, 10).flatten() < 6, 0, rand(2, 42).flatten())
    s[:, L.MODE] = torch.where(rand(0, 10).flatten() < 4, 0, rand(1, 3).flatten())
    s[:, L.AGE] = torch.where(s[:, L.MODE] != 0, rand(1, 25).flatten(), 0)
    s[:, L.LEFT] = torch.where(
        s[:, L.MODE] != 0, torch.where(s[:, L.MODE] == 1, 36, 30) - s[:, L.AGE], 0
    )
    s[:, L.SERIAL] = (s[:, L.MODE] != 0).int()
    a[:, :, 8] = (x[:, None] + rand(-4100, 4201, 4)).clamp(4400, 19700)
    a[:, :, 4] = torch.where(a[:, :, 8] <= x[:, None], 1, -1)
    a[:, :, 7] = rand(47, 59, 4)
    a[:, :, 9] = rand(6, 42, 4)
    a[:, :, 2] = torch.where(
        ((a[:, :, 8] - x[:, None]).abs() < 2300) & (rand(0, 10, 4) < 4), rand(5, 46, 4), 0
    )
    a[:, :, 6] = (a[:, :, 2] != 0).int()
    # Some shots arrive during a retarget after one or two confirmed deaths.
    a[:, 1:3, 9].masked_fill_(rand(0, 10, 2) < 3, 0)
    a[:, :, 12].masked_fill_(a[:, :, 9] == 0, 0)
    e.engine.lock()
    lead_bins = {
        "train": [2, 3, 4, 6, 7, 8, 10, 11, 12, 14, 15, 16, 18],
        "val": [5, 13],
        "test": [1, 9, 17],
    }
    choices = torch.tensor(lead_bins[split], device=device, dtype=torch.int)
    # A full six-way salvo from either side, plus a less frequent second one.
    for owner in range(2):
        direction = (rand(0, 2).flatten() * 2 - 1) if not owner else -primary
        if not owner:
            primary = direction
        lead = choices[rand(0, len(choices)).flatten().long()]
        age = rand(41, 52).flatten() - lead
        center = (x - 67) * 100 + rand(-79000, 79001).flatten() - direction * (age + lead) * 12990
        present = torch.ones_like(x) if not owner else (rand(0, 10).flatten() < 2).int()
        for j, (vx, vy) in enumerate(
            (
                (12990, 7500),
                (0, 15000),
                (-12990, 7500),
                (-12990, -7500),
                (0, -15000),
                (12990, -7500),
            )
        ):
            k = owner * 6 + j
            b = e.engine.shots[:, k]
            b[:, 0] = (k + 1) * present
            b[:, 1] = owner + 1
            b[:, 2] = center + vx * age
            b[:, 3] = 380000 + vy * age
            b[:, 4] = vx
            b[:, 5] = vy
            b[:, 6] = age
            b[:, 7] = present
    e.engine.control[:, 4] = 12
    return e.engine.save()


@torch.no_grad()
def teacher(bank, lo, allnet, device):
    # Actual alternative keys followed by frozen actions. Keep all outcomes.
    n = len(bank[0])
    ix = torch.arange(n, device=device).repeat_interleave(5)
    e = Volley(take(bank, ix), device)
    options = torch.arange(n * 5, device=device) % 5
    total = 0
    remote = 0
    melee = 0
    deal = 0
    waste = 0
    for i in range(10):
        a, p, z, *_ = decision(e, lo, allnet, "all")
        if i == 0:
            signals = p[::5].clone()
            ctx = z[::5].clone()
            teach = rule(signals, ctx).long()
            act = resolve(options, a, z)
        else:
            act = a
        r, t, u, m = e.advance(act)
        remote = remote + m["keeper_loss"]
        melee = melee + m["melee_loss"]
        deal = deal + m["damage"]
        waste = waste + m["requested"].float() + m["miss"].float()
    loss = remote * 1.4 + melee
    # Differential safety dominates; ties use the non-oracular simple rule.
    cost = (loss * 6.0 - deal * 0.012 + waste * 0.05).reshape(n, 5)
    cost.scatter_add_(1, teach[:, None], torch.full((n, 1), -4.0, device=device))
    best = cost.argmin(1)
    mask = (signals[:, :, 17].amax(1) > 0) & (ctx[:, 2] == 0)
    return (
        signals[mask],
        ctx[mask],
        best[mask],
        remote.reshape(n, 5)[mask],
        melee.reshape(n, 5)[mask],
        teach[mask],
    )


@torch.no_grad()
def rollout(bank, lo, core, net, arm, device, steps=12):
    env = Volley(bank, device)
    log = []
    hist = []
    for i in range(steps):
        base, p, z, *_ = decision(env, lo, core, "all")
        hot = (p[:, :, 17].amax(1) > 0) & ~env.done & (z[:, 2] == 0)
        if arm == "sample":
            logits, v = net(p, z)
            lp = logits.log_softmax(1)
            act = (lp - torch.empty_like(lp).exponential_().log()).argmax(1)
            code = resolve(act.masked_fill(~hot, 0), base, z)
        else:
            code = correct(arm, net, p, z, base)
        reward, t, u, m = env.advance(code)
        edit = code != base
        progress = m["damage"] * 0.012 + m["kills"] * 0.12 - 0.03 * m["miss"]
        r = (
            progress
            - 0.26 * m["keeper_loss"]
            - 0.20 * m["melee_loss"]
            - 0.026 * edit
            - 0.05 * m["requested"]
            + 0.5 * m["won"]
        )
        if arm == "sample":
            hist.append([p, z, act, lp.gather(1, act[:, None])[:, 0], v, r, t | u, hot])
        log.append(
            torch.stack(
                [
                    m["keeper_loss"],
                    m["melee_loss"],
                    edit,
                    m["damage"],
                    m["dash"],
                    m["miss"],
                    m["dead"] if "dead" in m else env.engine.s[:, L.HP] <= 0,
                ],
                1,
            )
        )
    env.engine.check()
    rec = torch.stack(log).sum(0)
    fields = ["keeper", "melee", "edits", "dealt", "dash", "miss", "dead_ticks"]
    summary = dict(zip(fields, rec.sum(0).tolist()))
    summary.update(
        n=len(bank[0]),
        total=summary["keeper"] + summary["melee"],
        unhurt=int((rec[:, :2].sum(1) == 0).sum()),
        worst=int(rec[:, :2].sum(1).max()),
    )
    if arm != "sample":
        return summary
    g = 0
    raw = []
    for p, z, act, lp, v, r, done, hot in reversed(hist):
        g = r + 0.976 * (~done) * g
        raw.append([p, z, act, lp, g, g - v, hot])
    data = [torch.cat(cols) for cols in zip(*raw)]
    selected = data[-1].nonzero().flatten()
    return summary, [k.index_select(0, selected) for k in data[:-1]]


def rank(r):
    return (-r["keeper"], -r["total"], r["unhurt"], -r["worst"], -r["edits"])


def train():
    log = OUT / "training"
    log.mkdir(exist_ok=False)
    torch.manual_seed(5312)
    torch.cuda.reset_peak_memory_stats()
    dev = "cuda"
    lo, core, net = branch(dev, False)
    start = time.perf_counter()
    hold = generate(1024, "val", dev)
    pool = generate(4096, "train", dev)
    p, z, y, remote, melee, rule_vote = teacher(pool, lo, core, dev)
    torch.save(pool, log / "training-bank.pt")
    np.savez_compressed(
        log / "examples.npz",
        p=p.cpu().numpy(),
        z=z.cpu().numpy(),
        label=y.cpu().numpy(),
        keeper=remote.cpu().numpy(),
        melee=melee.cpu().numpy(),
        rule=rule_vote.cpu().numpy(),
    )
    print("examples", len(y), torch.bincount(y).tolist(), flush=True)
    checks = []

    def save(name, opt):
        metrics = rollout(hold, lo, core, net, "neural", dev)
        path = log / (name + ".pt")
        torch.save(
            dict(
                net=net.state_dict(),
                optimizer=opt.state_dict(),
                rng=torch.cuda.get_rng_state(),
                metrics=metrics,
            ),
            path,
        )
        checks.append(dict(name=name, hash=sha(path), **metrics))
        csvout(log / "checkpoints.csv", checks)
        print(name, metrics, flush=True)

    def record(row):
        with (log / "curve.jsonl").open("a", encoding="utf8") as f:
            f.write(
                json.dumps(row | dict(wall=time.perf_counter() - start), allow_nan=False) + "\n"
            )

    opt = torch.optim.Adam(net.parameters(), lr=0.003, fused=True)
    for step in range(1, 241):
        idx = torch.randint(len(y), (512,), device=dev)
        out, _ = net(p[idx], z[idx])
        loss = F.cross_entropy(out, y[idx])
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        record(dict(stage="bc", step=step, loss=loss.item()))
        if step in (60, 120, 240):
            save("bc-%03d" % step, opt)
    opt = torch.optim.Adam(net.parameters(), lr=0.00038, eps=1e-5, fused=True)
    for step in range(1, 25):
        ix = torch.randint(len(pool[0]), (1536,), device=dev)
        stats, (pp, zz, a, old, ret, adv) = rollout(take(pool, ix), lo, core, net, "sample", dev)
        adv = (adv - adv.mean()) / (adv.std() + 1e-6)
        for ep in range(3):
            for ids in torch.randperm(len(a), device=dev).split(1024):
                logits, val = net(pp[ids], zz[ids])
                lp = logits.log_softmax(1)
                ratio = (lp.gather(1, a[ids, None])[:, 0] - old[ids]).exp()
                pol = -torch.minimum(ratio * adv[ids], ratio.clamp(0.82, 1.18) * adv[ids]).mean()
                vf = F.smooth_l1_loss(val, ret[ids])
                ent = -(lp.exp() * lp).sum(1).mean()
                cost = pol + 0.45 * vf - 0.013 * ent
                opt.zero_grad(set_to_none=True)
                cost.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 0.8)
                opt.step()
        record(
            dict(
                stage="ppo",
                step=step,
                active=len(a),
                value=vf.item(),
                policy=pol.item(),
                entropy=ent.item(),
                **stats,
            )
        )
        if step % 6 == 0:
            save("ppo-%03d" % step, opt)
    chosen = max(checks, key=rank)
    net.load_state_dict(
        torch.load(log / (chosen["name"] + ".pt"), map_location=dev, weights_only=True)["net"]
    )
    target = OUT / "model"
    target.mkdir(exist_ok=False)
    torch.save(net.state_dict(), target / "guard.pt")
    net.export(target / "guard.npz")
    write(
        target / "selection.json",
        dict(
            selected=chosen,
            seed=5312,
            ppo_steps=24 * 1536 * 12,
            elapsed=time.perf_counter() - start,
            device=torch.cuda.get_device_name(),
            peak_mib=torch.cuda.max_memory_allocated() / 2**20,
        ),
    )
    test = generate(2048, "test", dev)
    out = []
    for arm in ["all", "all_rule", "neural", "masked"]:
        for name, b in [("val", hold), ("test", test)]:
            out.append(dict(arm=arm, split=name, **rollout(b, lo, core, net, arm, dev)))
    csvout(log / "heldout.csv", out)
    print("finished", chosen, flush=True)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        train()
