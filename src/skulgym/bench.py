"""Headless end-to-end measurements. No model or graphics context is created."""

import argparse
import csv
import gc
import json
import os
import platform
import statistics
import threading
import time
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import psutil
import torch

from . import layout as L
from .env import SkulGym

MIB = 1024**2
SIZES = [1, 256, 1024, 4096, 8192, 16384]


class Sampler:
    """Whole-device NVML values on WDDM, separately from PyTorch allocations."""

    def __init__(self):
        self.values = []
        self.stop = threading.Event()
        self.error = None
        self.worker = threading.Thread(target=self.loop, daemon=True)

    def loop(self):
        import pynvml as nv

        try:
            nv.nvmlInit()
            try:
                handle = nv.nvmlDeviceGetHandleByIndex(0)
                while True:
                    util = nv.nvmlDeviceGetUtilizationRates(handle).gpu
                    used = nv.nvmlDeviceGetMemoryInfo(handle).used / MIB
                    self.values.append((util, used))
                    if self.stop.wait(0.12):
                        break
            finally:
                nv.nvmlShutdown()
        except nv.NVMLError as exc:
            self.error = str(exc)

    def start(self):
        self.proc = psutil.Process()
        psutil.cpu_percent()
        self.proc.cpu_percent()
        self.worker.start()

    def finish(self):
        self.stop.set()
        self.worker.join()
        return {
            "cpu_system_pct": psutil.cpu_percent(),
            "cpu_process_pct": round(self.proc.cpu_percent() / (psutil.cpu_count() or 1), 2),
            "gpu_device_pct": round(statistics.mean(x[0] for x in self.values), 2)
            if self.values
            else None,
            "device_peak_mib": round(max(x[1] for x in self.values), 2) if self.values else None,
            "nvml_samples": len(self.values),
            "nvml_error": self.error,
        }


def measure(n, variant, args):
    reuse = variant in ("reuse", "legal", "rust-reuse")
    gpu = variant not in ("rust", "rust-reuse")
    device = "cuda" if gpu else "cpu"
    gc.collect()
    if gpu:
        torch.cuda.synchronize()
        torch.cuda.empty_cache()
        base = torch.cuda.memory_allocated()
    from .config import Rules

    e = SkulGym(
        n,
        device,
        seed=args.seed,
        backend="warp" if gpu else "rust",
        threads=args.threads,
        config=Rules.load(args.config) if args.config else Rules(),
        reuse_buffers=reuse,
        block_dim=args.block,
    )
    env_mib = (torch.cuda.memory_allocated() - base) / MIB if gpu else 0
    gen = torch.Generator().manual_seed(12031)
    if variant == "legal":
        # Additional measurement includes masked selection, not model inference.
        bank = torch.rand((32, n, L.ACTIONS), generator=gen).to(device).unbind()

        def step(j):
            scores = bank[j % len(bank)]
            e.step(scores.masked_fill(~e.action_mask, -1.0).argmax(-1))
    else:
        bank = torch.randint(0, L.ACTIONS, (256, n), generator=gen).to(device).unbind()

        def step(j):
            e.step(bank[j % len(bank)])

    if gpu:
        torch.cuda.reset_peak_memory_stats()
        start_event = torch.cuda.Event(enable_timing=True)
        finish_event = torch.cuda.Event(enable_timing=True)

    def timed(count, reset=False):
        if gpu:
            torch.cuda.synchronize()
            start_event.record()
        tic = time.perf_counter_ns()
        if reset:
            for _ in range(count):
                e.reset()
        else:
            for j in range(count):
                step(j)
        if gpu:
            finish_event.record()
            torch.cuda.synchronize()
        elapsed = (time.perf_counter_ns() - tic) * 1e-9
        event_ms = start_event.elapsed_time(finish_event) if gpu else None
        return elapsed, event_ms

    timed(256)
    warm, _ = timed(256)
    # Equal-sized trials. Round up to a complete action-bank cycle.
    count = max(256, min(262144, 256 * round(args.seconds / warm)))
    e.reset(seed=args.seed)
    samples = []
    meter = Sampler()
    meter.start()
    for _ in range(args.trials):
        before = e.state[:, L.TOTAL].clone()
        elapsed, event = timed(count)
        actual = ((e.state[:, L.TOTAL] - before) & 1073741823).sum().item()
        samples.append({"calls": count, "physics": actual, "seconds": elapsed, "events_ms": event})
    telemetry = meter.finish()
    peak_mib = (torch.cuda.max_memory_allocated() - base) / MIB if gpu else 0
    span = sum(x["seconds"] for x in samples)
    physics = sum(x["physics"] for x in samples)
    calls = len(samples) * count
    assert n * calls <= physics <= n * calls * e.config.repeat

    # Isolated blocking latency is different from amortized throughput.
    isolated = sorted(timed(1)[0] * 1e6 for _ in range(51))
    timed(50, True)
    reset_us = [timed(256, True)[0] * 1e6 / 256 for _ in range(3)]
    row = {
        "mode": variant,
        "n": n,
        "calls": calls,
        "seconds": round(span, 6),
        "decisions_s": round(n * calls / span),
        "physics_s": round(physics / span),
        "batch_us": round(1e6 * span / calls, 3),
        "cuda_event_us": round(1e3 * sum(x["events_ms"] for x in samples) / calls, 3)
        if gpu
        else None,
        "isolated_p50_us": round(isolated[25], 3),
        "isolated_p95_us": round(isolated[48], 3),
        "reset_us": round(statistics.median(reset_us), 3),
        "env_mib": round(env_mib, 4),
        "torch_peak_mib": round(peak_mib, 4),
        **telemetry,
    }
    print(variant, n, row["decisions_s"], "decisions/s", row["physics_s"], "ticks/s", flush=True)
    return row, {
        "summary": row,
        "trials": samples,
        "reset_us": reset_us,
        "isolated_us": isolated,
        "nvml": meter.values,
        "rules": e.rule_hash,
    }


def metadata(args):
    import warp as wp

    gpu = torch.cuda.is_available()
    cpu = platform.processor()
    if os.name == "nt":
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as k:
            cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "os": platform.platform(),
        "python": platform.python_version(),
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "warp": wp.__version__,
        "psutil": psutil.__version__,
        "nvml": version("nvidia-ml-py"),
        "gpu": torch.cuda.get_device_name() if gpu else None,
        "gpu_mib": torch.cuda.get_device_properties(0).total_memory / MIB if gpu else None,
        "cpu": cpu,
        "logical": psutil.cpu_count(),
        "torch_threads": torch.get_num_threads(),
        "physical": psutil.cpu_count(logical=False),
        "ram_gib": psutil.virtual_memory().total / 1024**3,
        "args": vars(args),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=SIZES)
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=["cuda", "rust", "reuse", "legal", "rust-reuse"],
        default=["cuda", "rust", "reuse"],
    )
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=0.65, help="target seconds per trial")
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--block", type=int, default=128)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--out", default="reports-v2/benchmark")
    parser.add_argument("--config", help="optional rule overrides")
    args = parser.parse_args()
    # Keep the PyTorch host copy pool from competing with the Rayon workers.
    torch.set_num_threads(1)
    if args.seconds <= 0 or args.trials < 1:
        parser.error("positive seconds and trials required")
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    records = []
    report = {"host": metadata(args), "runs": records}
    with path.with_suffix(".csv").open("w", encoding="utf-8", newline="") as out:
        writer = None
        for mode in args.modes:
            for n in args.sizes:
                row, data = measure(n, mode, args)
                if writer is None:
                    writer = csv.DictWriter(out, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                out.flush()
                records.append(data)
                path.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
