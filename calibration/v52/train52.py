"""Bounded supervision and mixed-size PPO. No access to any real exam result."""

import time
from eval52 import *
from torch.nn import functional as F
from torch import nn

SEED = 523019
SCHEDULE = [(1, 5), (2, 8), (3, 23)]


def values(model, actor, x):
    residual, v = model(x)
    return 0.4 * actor(x[:, :80]) + residual, v


class Sampler:
    def __init__(self, e, actor, net, graph=True):
        self.env = e
        self.actor = actor
        self.net = net
        self.graph = None
        if graph and e.device.type == "cuda":
            e.gen = None  # PyTorch default generator has graph-safe offset tracking
            for _ in range(3):
                self.draw()
            self.graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(self.graph, stream=torch.cuda.current_stream()):
                self.buffers = self.draw()

    @torch.no_grad()
    def draw(self):
        x = self.env.observe()
        logits, v = values(self.net, self.actor, x)
        logp = logits.log_softmax(1)
        action = (logp - torch.empty_like(logp).exponential_().log()).argmax(1)
        r, t, u, m = self.env.advance(action)
        stats = torch.stack([m["won"], m["clean"], m["loss"], m["elapsed"], u, t | u], 1)
        return x, action, logp.gather(1, action[:, None])[:, 0], v, r * 0.1, t | u, stats

    @torch.no_grad()
    def step(self):
        if self.graph is None:
            return self.draw()
        self.graph.replay()
        return tuple(t.clone() for t in self.buffers)

    @torch.no_grad()
    def rollout(self, n=32):
        seq = [self.step() for _ in range(n)]
        x, a, old, v, r, done, stats = [torch.stack(k) for k in zip(*seq)]
        last = self.net(self.env.observe())[1]
        g = torch.zeros_like(last)
        adv = torch.empty_like(v)
        for i in reversed(range(n)):
            future = (~done[i]) * 0.992
            g = r[i] - v[i] + future * (last + 0.95 * g)
            adv[i] = g
            last = v[i]
        ret = adv + v
        adv = (adv - adv.mean()) / (adv.std() + 1e-6)
        return [q.flatten(0, 1) for q in (x, a, old, adv, ret)], stats.sum((0, 1))


def update(net, actor, opt, data, epochs=2):
    x, a, old, adv, ret = data
    entries = []
    for _ in range(epochs):
        order = torch.randperm(len(x), device=x.device)
        for ix in order.split(8192):
            scores, val = values(net, actor, x[ix])
            lp = scores.log_softmax(1)
            log = lp.gather(1, a[ix, None])[:, 0]
            ratio = (log - old[ix]).exp()
            policy = -torch.minimum(ratio * adv[ix], ratio.clamp(0.85, 1.15) * adv[ix]).mean()
            vf = F.smooth_l1_loss(val, ret[ix])
            ent = -(lp.exp() * lp).sum(1).mean()
            cost = policy + 0.35 * vf - 0.009 * ent
            opt.zero_grad(set_to_none=True)
            cost.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 0.7)
            opt.step()
            entries.append(
                torch.stack([policy, vf, ent, ((ratio - 1) - (log - old[ix])).mean()]).detach()
            )
    return torch.stack(entries).mean(0)


def train():
    log = OUT / "training"
    log.mkdir(exist_ok=False)
    write(
        log / "plan.json",
        dict(
            seed=SEED,
            schedule=SCHEDULE,
            n=2048,
            horizon=32,
            updates=36,
            lr=1.4e-4,
            imitation=160,
            selection="Mixed validation, wins, clean, negative total loss, worst, p95, then time and action cost. No exam access.",
        ),
    )
    torch.manual_seed(SEED)
    device = "cuda"
    tic = time.perf_counter()
    net = SetActor().to(device)
    actor = baseline(device)
    trainbanks = banks("train", device)
    v = combine(list(banks("val", device).values()))
    val = Mob(n=len(v[0]), device=device, bank=v, auto=False)
    checks = []

    def checkpoint(stage, opt):
        data, _ = evaluate(val, actor, "all", net)
        stats = summary(data)
        path = log / (stage + ".pt")
        torch.save(
            dict(
                net=net.state_dict(),
                optimizer=opt.state_dict(),
                rng=torch.cuda.get_rng_state(),
                tag=stage,
                validation=stats,
            ),
            path,
        )
        checks.append(dict(stage=stage, sha=sha(path), **stats))
        csvout(log / "checkpoints.csv", checks)
        print(stage, stats, flush=True)

    with np.load(OUT / "teacher.npz") as z:
        x, y, keep = [torch.tensor(z[k], device=device) for k in ("x", "y", "anchors")]
    opt = torch.optim.Adam(net.parameters(), lr=0.0013, fused=True)

    def record(row):
        with (log / "curve.jsonl").open("a", encoding="utf8") as f:
            f.write(
                json.dumps(row | {"seconds": time.perf_counter() - tic}, allow_nan=False) + "\n"
            )

    for j in range(160):
        ix = torch.randint(len(x), (256,), device=device)
        anchor = keep[torch.randint(len(keep), (512,), device=device)]
        inp = torch.cat([x[ix], anchor])
        scores, _ = values(net, actor, inp)
        loss = F.cross_entropy(scores[:256], y[ix])
        freeze = F.kl_div(
            scores[256:].log_softmax(1),
            (0.4 * actor(anchor[:, :80])).softmax(1),
            reduction="batchmean",
        )
        opt.zero_grad(set_to_none=True)
        (loss + 1.3 * freeze).backward()
        opt.step()
        record(dict(phase="imitation", step=j + 1, ce=loss.item(), kl=freeze.item()))
        if j + 1 in (40, 80, 160):
            checkpoint(f"bc-{j + 1}", opt)
    opt = torch.optim.Adam(net.parameters(), lr=0.00014, eps=1e-5, fused=True)
    update_id = 0
    for level, budget in SCHEDULE:
        b = combine(
            [
                trainbanks[k]
                for k in ([1] if level == 1 else [1, 2, 2] if level == 2 else [1, 2, 3, 3, 4])
            ]
        )
        e = Mob(n=2048, bank=b, device=device, auto=True, seed=SEED + level)
        sample = Sampler(e, actor, net)
        for j in range(budget):
            data, stats = sample.rollout()
            metrics = update(net, actor, opt, data)
            update_id += 1
            result = dict(
                phase="ppo",
                level=level,
                step=update_id,
                decisions=update_id * 2048 * 32,
                **dict(zip(("win", "clean", "loss", "frames", "timeout", "done"), stats.tolist())),
                **dict(zip(("policy", "value", "entropy", "kl"), metrics.tolist())),
            )
            record(result)
            if j + 1 == budget or (level == 3 and (j + 1) % 6 == 0):
                checkpoint(f"ppo-{update_id}", opt)
    best = max(checks, key=rank)
    folder = OUT / "model"
    folder.mkdir(exist_ok=False)
    net.load_state_dict(torch.load(log / (best["stage"] + ".pt"), weights_only=True)["net"])
    net.export(folder / "selected.npz")
    torch.save(net.state_dict(), folder / "selected.pt")
    write(
        folder / "selection.json",
        dict(
            best=best,
            elapsed=time.perf_counter() - tic,
            device=torch.cuda.get_device_name(),
            seed=SEED,
        ),
    )
    print("selected", best["stage"], flush=True)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        train()
