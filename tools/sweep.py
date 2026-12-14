"""Controlled layout, launch configuration and Rayon thread sweep."""

import argparse
import csv
import statistics
import time
from pathlib import Path

import torch

from skulgym import SkulGym


def measure(n, gpu, layout, block, threads, reuse, rounds, calls):
    e = SkulGym(
        n,
        device="cuda" if gpu else "cpu",
        backend="warp" if gpu else "rust",
        threads=threads,
        layout=layout,
        reuse_buffers=reuse,
        block_dim=block,
    )
    bank = (
        torch.randint(15, (256, n), generator=torch.Generator().manual_seed(321))
        .to(e.device)
        .unbind()
    )

    def run(count):
        if gpu:
            torch.cuda.synchronize()
        start = time.perf_counter()
        for j in range(count):
            e.step(bank[j % len(bank)])
        if gpu:
            torch.cuda.synchronize()
        return (time.perf_counter() - start) * 1e6 / count

    run(256)
    samples = [run(calls) for _ in range(rounds)]
    return [
        n,
        e.backend,
        str(gpu),
        layout,
        block,
        threads,
        reuse,
        round(statistics.median(samples), 3),
        *(round(x, 3) for x in samples),
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("reports/sweep.csv"))
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--calls", type=int, default=640)
    parser.add_argument("--sizes", type=int, nargs="+", default=[256, 4096, 16384])
    args = parser.parse_args()
    with args.out.open("w", newline="", encoding="utf-8") as stream:
        w = csv.writer(stream)
        w.writerow(
            ["n", "backend", "cuda", "layout", "block", "threads", "reuse", "median_us"]
            + [f"trial{j}_us" for j in range(args.rounds)]
        )
        for n in args.sizes:
            configs = [
                (True, layout, k, 0, True) for layout in ("aos", "soa") for k in (32, 64, 128, 256)
            ]
            configs += [(True, "soa", 128, 0, False)]
            configs += [(False, "aos", 0, k, True) for k in (1, 4, 8, 12, 16, 24, 32)]
            for gpu, layout, k, t, r in configs:
                result = measure(n, gpu, layout, k or 128, t, r, args.rounds, args.calls)
                print(*result, flush=True)
                w.writerow(result)
                stream.flush()


if __name__ == "__main__":
    main()
