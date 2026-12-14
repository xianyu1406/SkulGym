"""CUDA wall time includes launch, resets, copies inside the pipeline and (in train mode) backprop."""

from train52 import *
import gc, statistics
from skulgym.mob import Engine, CODES


def measure(n, cap, mode, b):
    torch.manual_seed(5207)
    batch = 32
    if mode == "physics":
        engine = Engine(n, "cuda", capacity=cap)
        ids = torch.arange(n, device="cuda") % len(b[0])
        keys = torch.tensor(CODES, device="cuda")[torch.randint(9, (batch, n), device="cuda")]

        def work():
            engine.load(b, ids)
            # Count only actual decisions and substeps prior to termination.
            tally = []
            for c in keys.unbind():
                f = engine.tick(c)
                tally.append(f[:, :, 0].clone())
            live = torch.cat(tally, 0)
            return torch.stack([live[:, 0].sum(), live.sum()])
    else:
        env = Mob(n=n, bank=b, device="cuda", auto=True)
        net = SetActor().cuda()
        net.load_state_dict(
            torch.load(OUT / "model/selected.pt", map_location="cuda", weights_only=True)
        )
        actor = baseline("cuda")
        opt = torch.optim.Adam(net.parameters(), lr=0.00014, eps=1e-5, fused=True)
        agent = Sampler(env, actor, net)
        if mode == "sample":

            def work():
                frames = torch.stack([agent.step()[-1][:, 3] for _ in range(batch)]).sum()
                return torch.stack((frames.new_full((), n * batch), frames))
        else:

            def work():
                data, stats = agent.rollout(batch)
                update(net, actor, opt, data)
                return torch.stack((stats.new_full((), n * batch), stats[3]))

    work()
    work()
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    results = []
    iterations = 16 if mode == "physics" else 4 if mode == "sample" else 2
    for trial in range(5):
        torch.cuda.synchronize()
        t = time.perf_counter()
        totals = torch.stack([work() for _ in range(iterations)]).sum(0)
        torch.cuda.synchronize()
        elapsed = time.perf_counter() - t
        count, frames = totals.tolist()
        results.append(
            dict(
                entities=cap,
                n=n,
                mode=mode,
                trial=trial,
                seconds=elapsed,
                decisions=count,
                ticks=frames,
                decisions_s=round(count / elapsed),
                ticks_s=round(frames / elapsed),
                batch_us=round(1e6 * elapsed / (batch * iterations), 2),
            )
        )
    peak = torch.cuda.max_memory_allocated() / 2**20
    reserve = torch.cuda.max_memory_reserved() / 2**20
    point = sorted(results, key=lambda r: r["decisions_s"])[2]
    return point | dict(allocated_MiB=round(peak, 2), reserved_MiB=round(reserve, 2)), results


def run(dest):
    trials = []
    stats = []
    dest.mkdir(parents=True, exist_ok=True)
    assert not (dest / "benchmark.csv").exists()
    for cap in (1, 2, 3):
        cases = read(CFG / "val.json")[str(cap)]
        b = prepare(cases, capacity=cap)
        ix = (b[0][:, 71] == 100).nonzero().flatten()
        b = take(b, ix)
        for n in (256, 1024, 4096):
            for name in ("physics", "sample", "ppo"):
                gc.collect()
                torch.cuda.empty_cache()
                row, q = measure(n, cap, name, b)
                stats.append(row)
                trials += q
                print(
                    cap,
                    n,
                    name,
                    row["decisions_s"],
                    row["ticks_s"],
                    row["allocated_MiB"],
                    flush=True,
                )
    csvout(dest / "benchmark-all.csv", trials)
    csvout(dest / "benchmark.csv", stats)
    write(
        dest / "machine.json",
        dict(
            time=now(),
            torch=torch.__version__,
            cuda=torch.version.cuda,
            device=torch.cuda.get_device_name(),
            capacity=torch.cuda.get_device_properties(0).total_memory,
        ),
    )


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        run(OUT / "benchmark")
