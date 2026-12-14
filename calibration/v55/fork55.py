"""Batched GPU graphs for validated counterfactual teaching. Compare all ten labels to original rollouts."""

import time
import torch
from common55 import *
from heldout54 import Ground, policy, load_actor, batch, opponents, manual, score


class ForkGraph:
    def __init__(self, b, graph=True):
        dev = "cuda"
        n = len(b[0])
        self.n = n
        self.actor = load_actor(dev)
        self.env = Ground(b, n=n * 3, device=dev, horizon=720)
        self.index = torch.arange(n, device=dev).repeat(3)
        self.w = torch.tensor(manual(), device=dev).repeat(n * 3, 1)
        self.mode = torch.ones(n * 3, device=dev, dtype=torch.long)
        self.forced = torch.arange(3, device=dev).repeat_interleave(n)
        self.rank = torch.arange(1, 5, device=dev)[None]
        self.times = torch.zeros((3 * n, 4), device=dev, dtype=torch.long)
        self.cumulative = torch.zeros_like(self.times)
        self.post = torch.zeros_like(self.forced)
        self.opening = torch.zeros_like(self.forced)
        self.short = torch.zeros_like(self.forced)
        self.graph = None
        if graph:
            for _ in range(3):
                self.step()
            self.graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(self.graph, stream=torch.cuda.current_stream()):
                self.step()

    def step(self):
        e = self.env
        keys, _, _ = policy(e, self.w, self.mode, self.actor, self.forced)
        pre = e.time.clone()
        self.opening.copy_(torch.where(pre == 0, keys, self.opening))
        previous = e.deaths.clone()
        health = e.harm.clone()
        _, _, _, m = e.advance(keys)
        log = m["log"][:, :, 17:].reshape(self.n * 3, 4, 4, 12)
        for frame in range(4):
            loss = log[:, frame, :, 8].sum(1)
            health.add_(loss.int())
            kills = (log[:, frame, :, 11] * e.engine.entities[:, :, 11]).sum(1)
            changed = (previous[:, None] < self.rank) & (
                previous[:, None] + kills[:, None] >= self.rank
            )
            clock = pre + frame + 1
            self.times.copy_(torch.where(changed, clock[:, None], self.times))
            self.cumulative.copy_(torch.where(changed, health[:, None], self.cumulative))
            past = clock - self.times[:, 2]
            self.post.add_(loss * ((self.times[:, 2] > 0) & (past > 0) & (past <= 150)))
            previous.add_(kills.int())

    @torch.no_grad()
    def roll(self, b):
        e = self.env
        e.bank = b
        e._reset(self.index)
        self.times.zero_()
        self.cumulative.zero_()
        self.post.zero_()
        obs, player, mask = opponents(e)
        _, f, _, _ = score(obs, player, mask & False, self.w, torch)
        x = torch.cat(
            (
                f[: self.n, :3],
                obs[: self.n, :3, [0, 1, 3, 4]]
                / torch.tensor([8.0, 4.0, 1.0, 60.0], device="cuda"),
            ),
            2,
        )
        for i in range(180):
            if self.graph:
                self.graph.replay()
            else:
                self.step()
            if i == 15:
                self.short.copy_(e.harm)
            if i % 20 == 19 and e.done.all():
                break
        v = (
            torch.stack(
                (
                    self.opening,
                    self.short,
                    self.times[:, 0],
                    self.times[:, 2],
                    self.times[:, 3],
                    self.cumulative[:, 0],
                    self.cumulative[:, 2],
                    e.harm,
                    self.post,
                    e.deaths,
                ),
                1,
            )
            .reshape(3, self.n, -1)
            .transpose(0, 1)
        )
        return x, v, e.time.clone()


def validate():
    pool = {}
    for label in ("train", "validation", "test"):
        path = OUT / "learning"
        data = read(path / (label + ".json"))
        with np.load(path / (label + ".npz")) as raw:
            for j in range(0, len(data), 256):
                rows = data[j : j + 256]
                bank = batch(rows, "cuda")
                if len(rows) not in pool:
                    pool[len(rows)] = ForkGraph(bank)
                x, r, t = pool[len(rows)].roll(bank)
                np.testing.assert_array_equal(x.cpu().numpy(), raw["x"][j : j + 256])
                np.testing.assert_array_equal(r.cpu().numpy(), raw["r"][j : j + 256])
        print(label, len(data) * 3, "all ten fields and features matched", flush=True)


def profile():
    torch.set_num_threads(2)
    data = read(OUT / "learning/train.json")
    report = []
    for n, graph in [(256, False), (256, True), (1024, True), (2048, True)]:
        b = batch(data[:n], "cuda")
        r = ForkGraph(b, graph)
        r.roll(b)
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        with np.load(OUT / "learning/train.npz") as d:
            expected = d["r"][:n]
        for rep in range(3):
            torch.cuda.synchronize()
            start = time.perf_counter()
            work = time.process_time()
            x, result, frames = r.roll(b)
            torch.cuda.synchronize()
            dt = time.perf_counter() - start
            cpu = time.process_time() - work
            different = int((result.cpu().numpy() != expected).any(2).sum())
            steps = int(((frames + 3) // 4).sum())
            ticks = int(frames.sum())
            report.append(
                dict(
                    batch=n * 3,
                    graph=int(graph),
                    rep=rep,
                    seconds=dt,
                    cpu_cores=cpu / dt,
                    branches_s=n * 3 / dt,
                    decisions_s=round(steps / dt),
                    frames_s=round(ticks / dt),
                    peak_mib=torch.cuda.max_memory_allocated() / 2**20,
                    different=different,
                )
            )
        print(report[-1], flush=True)
        del r
        torch.cuda.empty_cache()
    csvout(OUT / "graph.csv", report)


if __name__ == "__main__":
    torch.set_num_threads(2)
    with torch.no_grad(), torch.cuda.stream(torch.cuda.Stream()):
        validate()
        profile()
