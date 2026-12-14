"""Synchronized player + V4 duel throughput. No backward pass, no client or visualization."""

import argparse
import gc
import statistics
import time
from pathlib import Path

import psutil
import pynvml as nv
import torch
from design import OUT, partitions, write
from seal4 import verify
from train import FastStep

from skulgym.agent2 import SkulAgent2
from skulgym.duel.env import Duel


@torch.no_grad()
def measure(n, model, handle, seconds):
    torch.cuda.reset_peak_memory_stats()
    env = Duel(partitions()[0], n)
    env.stage = 3
    step = FastStep(env, True)
    count = torch.zeros(2, dtype=torch.int64, device="cuda")

    def rollout():
        _, _, _, _, info = step(model(env.obs))
        count[0] += info["elapsed"].sum()
        count[1] += info["killed"].sum()

    for _ in range(128):
        rollout()
    count.zero_()
    torch.cuda.synchronize()
    util, memory, cpu = [], [], []
    proc = psutil.Process()
    proc.cpu_percent()
    psutil.cpu_percent()
    start = time.perf_counter()
    last = start
    calls = 0
    while True:
        for _ in range(96):
            rollout()
        calls += 96
        torch.cuda.synchronize()
        now = time.perf_counter()
        if now - last >= 0.1:
            util.append(nv.nvmlDeviceGetUtilizationRates(handle).gpu)
            memory.append(nv.nvmlDeviceGetMemoryInfo(handle).used / 2**20)
            cpu.append(psutil.cpu_percent())
            last = now
        if now - start >= seconds:
            break
    elapsed = now - start
    proc_percent = proc.cpu_percent() / psutil.cpu_count()
    for _ in range(10):
        env.reset()
    torch.cuda.synchronize()
    before = time.perf_counter()
    for _ in range(300):
        env.reset()
    torch.cuda.synchronize()
    reset_ms = (time.perf_counter() - before) * 1000 / 300
    physics, kills = count.tolist()
    assert 0 < physics <= n * calls * 4
    return dict(
        n=n,
        calls=calls,
        seconds=elapsed,
        decisions_per_second=n * calls / elapsed,
        physics_per_second=physics / elapsed,
        physics=physics,
        kills=kills,
        mean_step_ms=elapsed * 1000 / calls,
        mean_reset_ms=reset_ms,
        torch_peak_mib=torch.cuda.max_memory_allocated() / 2**20,
        total_gpu_peak_mib=max(memory),
        gpu_busy=statistics.mean(util),
        total_cpu_busy=statistics.mean(cpu),
        process_cpu_normalized=proc_percent,
        samples=len(cpu),
    )


def main(folder, seconds):
    verify()
    nv.nvmlInit()
    try:
        h = nv.nvmlDeviceGetHandleByIndex(0)
        assert nv.nvmlDeviceGetName(h) == torch.cuda.get_device_name()
        model = SkulAgent2(OUT / "model/actor.npz")
        rows = []
        for n in (1, 256, 1024, 4096, 8192, 16384):
            gc.collect()
            torch.cuda.empty_cache()
            r = measure(n, model, h, seconds)
            rows.append(r)
            print(
                n,
                round(r["decisions_per_second"]),
                round(r["physics_per_second"]),
                round(r["mean_step_ms"], 4),
                flush=True,
            )
        write(
            folder / "benchmark.json",
            dict(
                gpu=torch.cuda.get_device_name(),
                torch=str(torch.__version__),
                device=0,
                actor="target4",
                frames_per_decision=4,
                warmup=128,
                reset_samples=300,
                workload="CUDA actor + argmax + Duel.step graph + autoreset + counting. End synchronized every 96 batches. Whole-device NVML and system CPU include concurrent activity.",
                measurements=rows,
            ),
        )
    finally:
        nv.nvmlShutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT / "recomputed")
    parser.add_argument("--seconds", type=float, default=2.5)
    opts = parser.parse_args()
    with torch.cuda.stream(torch.cuda.Stream()):
        main(opts.out, max(1.0, opts.seconds))
