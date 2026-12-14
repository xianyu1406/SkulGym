"""Separated CUDA profiles. The update path ranks a full population and adapts covariance."""

from training54 import *
from skulgym.tactics.core import CODES
import gc


def bench(n, mode):
    width = n // 24
    cases = samples(546511, width, 1)
    b = batch(cases, "cuda")
    actor = load_actor("cuda")
    rng = np.random.default_rng(5478)
    c = CMA(encode(manual()))
    r = Runner(n, "cuda", actor, b, horizon=256)
    initial = rng.normal(size=(24, 15)) * 0.6 + encode(manual())
    fixed = [decode(x) for x in initial]
    ids = torch.arange(n, device="cuda") % width
    commands = torch.tensor(CODES, device="cuda")[torch.randint(9, (64, n), device="cuda")]

    def work():
        if mode == "physics":
            e = r.e.engine
            e.load(b, ids)
            stamps = []
            for a in commands.unbind():
                stamps.append(e.tick(a)[:, :, 0].clone())
            s = torch.cat(stamps, 0)
            return torch.stack([s[:, 0].sum(), s.sum()]).tolist()
        z = c.draw(rng, 24) if mode == "update" else None
        p = [decode(x) for x in z] if mode == "update" else fixed
        arrays = r.run(b, p)
        if mode == "update":
            order = sorted(range(24), key=lambda i: rank(summary(arrays[i])), reverse=True)
            c.adapt(z[order])
        counts = arrays[:, :, 3]
        return int(((counts + 3) // 4).sum()), int(counts.sum())

    work()
    work()
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    data = []
    for j in range(5):
        torch.cuda.synchronize()
        t = time.perf_counter()
        decisions, frames = work()
        torch.cuda.synchronize()
        dt = time.perf_counter() - t
        data.append(
            dict(
                n=n,
                mode=mode,
                rep=j,
                seconds=dt,
                decisions=decisions,
                ticks=frames,
                decisions_s=round(decisions / dt),
                frames_s=round(frames / dt),
                batch_us=round(dt * 1e6 / 64, 2),
                peak_mib=round(torch.cuda.max_memory_allocated() / 2**20, 3),
                reserved_mib=round(torch.cuda.max_memory_reserved() / 2**20, 3),
            )
        )
    return data


def main():
    torch.manual_seed(5484)
    rows = []
    tab = []
    for n in (768, 1536, 3072):
        for mode in ("physics", "inference", "update"):
            gc.collect()
            torch.cuda.empty_cache()
            data = bench(n, mode)
            stat = sorted(data, key=lambda r: r["decisions_s"])[2]
            print(stat, flush=True)
            tab.append(stat)
            rows.extend(data)
    csvout(OUT / "benchmark.csv", tab)
    csvout(OUT / "benchmark-all.csv", rows)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        main()
