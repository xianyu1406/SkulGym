"""GPU inference includes the selector, reordering, frozen controller, physics and resets."""

from pathlib import Path
import time, gc, torch
from common51 import ROOT, OUT, CFG, read, write, verify
from batch51 import Priority, prepare, legal, gather
from skulgym.priority.agent import SkulAgent51


@torch.no_grad()
def run(folder):
    verify()
    bank = prepare(read(CFG / "val.json"), device="cuda", seed=12168)
    bank = gather(bank, legal(bank).nonzero().flatten())
    summary = []
    for mode in ("opening", "active"):
        player = SkulAgent51(ROOT, mode=mode)
        for n in (256, 1024, 4096, 8192, 16384):
            gc.collect()
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
            env = Priority([], n, device="cuda", bank=bank, auto=True)
            totals = torch.zeros(4, dtype=torch.int64, device="cuda")

            def step(env=env, totals=totals, player=player):
                a, sw, _ = player.select(env)
                _, _, _, _, info = env.step(a)
                totals.add_(
                    torch.stack(
                        [info["elapsed"].sum(), info["killed"].sum(), sw.sum(), info["clean"].sum()]
                    )
                )

            for _ in range(32):
                step()
            graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(graph, stream=torch.cuda.current_stream()):
                step()
            for _ in range(100):
                graph.replay()
            totals.zero_()
            torch.cuda.synchronize()
            tic = time.perf_counter()
            calls = 0
            while True:
                for _ in range(256):
                    graph.replay()
                torch.cuda.synchronize()
                calls += 256
                seconds = time.perf_counter() - tic
                if seconds >= 1.8:
                    break
            ticks, kills, active, clean = totals.tolist()
            assert (
                0 < ticks <= 4 * n * calls
                and kills > 0
                and (active == 0 if mode == "opening" else active > 0)
            )
            record = dict(
                mode=mode,
                n=n,
                seconds=seconds,
                batches=calls,
                elapsed=ticks,
                kills=kills,
                active=active,
                clean=clean,
                decisions_per_second=n * calls / seconds,
                physics_per_second=ticks / seconds,
                batch_ms=seconds * 1000 / calls,
                torch_mib=torch.cuda.max_memory_allocated() / 2**20,
            )
            summary.append(record)
            print(
                mode,
                n,
                round(record["decisions_per_second"]),
                round(record["batch_ms"], 4),
                active,
                flush=True,
            )
            del graph, env, step
    write(
        folder / "throughput.json",
        dict(
            gpu=torch.cuda.get_device_name(),
            torch=str(torch.__version__),
            warmup=132,
            protocol="Single CUDA graph: shared high scorer, priority exchange, V5 actor, four physical ticks, autoreset and counters. Synchronized every 256 batches. Full batch scorer evaluated even in opening-only control.",
            measurements=summary,
        ),
    )


if __name__ == "__main__":
    import sys

    with torch.cuda.stream(torch.cuda.Stream()):
        run(OUT / ("results" if "--record" in sys.argv else "recomputed"))
