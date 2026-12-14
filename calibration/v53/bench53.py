"""CUDA-synchronized throughput on the locked GPU controller. No optimizer or real client."""

from common53 import *
from skulgym.volley.agent import VolleyGym, SkulAgent53
from learn53 import generate
from skulgym.mob import take
import gc, torch, time


@torch.no_grad()
def measure(n, mode, b):
    ix = torch.arange(n, device="cuda") % len(b[0])
    env = VolleyGym(b, "cuda", n=n)
    actor = SkulAgent53("neural")

    def block():
        stats = torch.zeros(4, device="cuda", dtype=torch.long)
        env._reset(ix)
        for j in range(12):
            obs = env.observation()
            a = actor(obs)
            q = env.advance(a)[-1]
            stats += torch.stack(
                [
                    (q["elapsed"] > 0).sum(),
                    q["elapsed"].sum(),
                    q["overflow"].sum(),
                    q["keeper_loss"].sum(),
                ]
            )
        return stats

    for _ in range(2):
        block()
    if mode == "graph":
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph, stream=torch.cuda.current_stream()):
            counts = block()

        def run():
            graph.replay()
            return counts.clone()
    else:
        run = block
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    table = []
    for trial in range(5):
        torch.cuda.synchronize()
        start = time.perf_counter()
        total = torch.stack([run() for _ in range(4)]).sum(0)
        torch.cuda.synchronize()
        sec = time.perf_counter() - start
        d, t, miss, hp = total.tolist()
        assert not miss
        table.append(
            dict(
                n=n,
                mode=mode,
                trial=trial,
                seconds=sec,
                decisions=d,
                ticks=t,
                loss=hp,
                decisions_s=round(d / sec),
                ticks_s=round(t / sec),
                us_per_batch=round(1e6 * sec / 48, 2),
                peak_MiB=round(torch.cuda.max_memory_allocated() / 2**20, 2),
                reserved_MiB=round(torch.cuda.max_memory_reserved() / 2**20, 2),
            )
        )
    return table


def main():
    result = []
    trials = []
    for n in (256, 1024, 4096):
        rows = []
        b = generate(n, "test", "cuda")
        for mode in ("eager", "graph"):
            gc.collect()
            torch.cuda.empty_cache()
            q = measure(n, mode, b)
            v = sorted(q, key=lambda v: v["decisions_s"])[2]
            print(v, flush=True)
            result.append(v)
            trials.extend(q)
            rows.append((v["decisions"], v["ticks"], v["loss"]))
        assert rows[0] == rows[1]
    csvout(OUT / "benchmark.csv", result)
    csvout(OUT / "benchmark-all.csv", trials)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        main()
