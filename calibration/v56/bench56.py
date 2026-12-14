"""Synchronized timing of local sensitivity analysis, including input materialization."""

from common56 import *
import time, torch
from branch56 import branches


def profile():
    p = [q for q in csvread(OUT / "local.csv") if int(q["eligible"])]
    torch.set_num_threads(2)
    a = branches(p, "cpu")
    b = branches(p, "cuda")
    torch.cuda.synchronize()
    np.testing.assert_allclose(a.numpy(), b.cpu().numpy(), rtol=1e-11, atol=1e-11)
    log = []
    for dev in ("cpu", "cuda"):
        fn = lambda: branches(p, dev)
        sync = lambda: torch.cuda.synchronize() if dev == "cuda" else None
        fn()
        sync()
        if dev == "cuda":
            torch.cuda.reset_peak_memory_stats()
        for i in range(7):
            sync()
            cpu = time.process_time()
            t = time.perf_counter()
            scores = fn()
            sync()
            elapsed = time.perf_counter() - t
            cpu = time.process_time() - cpu
            log.append(
                dict(
                    device=dev,
                    rep=i,
                    elapsed=elapsed,
                    cpu_cores=cpu / elapsed,
                    candidates=int(np.prod(scores.shape[:-1])),
                    candidates_per_second=int(np.prod(scores.shape[:-1]) / elapsed),
                    peak_torch_mib=torch.cuda.max_memory_allocated() / 2**20
                    if dev == "cuda"
                    else 0,
                )
            )
        print(sorted(log[-7:], key=lambda r: r["elapsed"])[3])
    csvout(OUT / "branch-benchmark.csv", log)


if __name__ == "__main__":
    profile()
