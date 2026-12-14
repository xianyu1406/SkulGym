"""Matched V2 and V3 batches, same prerecorded command bank; no model or rendering."""

import argparse
import json
import sys
import time
from pathlib import Path

import torch

import skulgym
from skulgym import Rules, SkulGym
from skulgym import layout as L

sys.path.append(str(Path(__file__).resolve().parents[1]))
from controls import SharedWindow


def run(version, name, n=4096):
    legacy = version == 2
    config = Rules.load("configs/v2/motion.json" if legacy else "configs/v3/training.json")
    assert config.repeat == 4 and Path(skulgym.__file__).resolve().is_relative_to(Path.cwd())
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    base = torch.cuda.memory_allocated()
    env = SkulGym(n, device="cuda", config=config, seed=20261212, reuse_buffers=name != "owned")
    memory = torch.cuda.memory_allocated() - base
    gen = torch.Generator().manual_seed(5418)
    actions = torch.randint(0, 15, (256, n), generator=gen).cuda().unbind()
    width = env.num_actions if name == "full96" else 15
    scores = torch.rand((32, n, width), generator=gen).cuda().unbind()
    window = SharedWindow(env)
    torch.cuda.reset_peak_memory_stats()

    def segment(count):
        before = env.state[:, L.TOTAL].clone()
        a, b = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        torch.cuda.synchronize()
        a.record()
        start = time.perf_counter_ns()
        for j in range(count):
            if name in ("owned", "reuse"):
                env.step(actions[j % 256])
            else:
                cmd = scores[j % 32].masked_fill(~env.action_mask[:, :width], -1.0).argmax(-1)
                env.step(cmd)
                if name == "shared":
                    window.read()
        b.record()
        torch.cuda.synchronize()
        wall = (time.perf_counter_ns() - start) * 1e-9
        physical = int(((env.state[:, L.TOTAL] - before) & 1073741823).sum())
        return dict(seconds=wall, event_ms=a.elapsed_time(b), ticks=physical, calls=count)

    segment(256)
    segment(256)
    stats = [segment(4096) for _ in range(3)]
    seconds = sum(r["seconds"] for r in stats)
    calls = sum(r["calls"] for r in stats)
    row = dict(
        mode=name,
        version=version,
        decisions_s=round(calls * n / seconds),
        physical_s=round(sum(r["ticks"] for r in stats) / seconds),
        batch_us=round(seconds * 1e6 / calls, 3),
        events_us=round(1e3 * sum(r["event_ms"] for r in stats) / calls, 3),
        env_mib=round(memory / 2**20, 4),
        peak_mib=round((torch.cuda.max_memory_allocated() - base) / 2**20, 4),
        samples=stats,
        rule_hash=env.rule_hash,
    )
    print(version, name, row["decisions_s"], flush=True)
    return row


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    torch.set_num_threads(1)
    modes = ["owned", "reuse", "legal", "shared"] + ([] if args.version == 2 else ["full96"])
    data = dict(
        n=4096,
        torch=torch.__version__,
        device=torch.cuda.get_device_name(),
        module=skulgym.__file__,
        samples=[run(args.version, m) for m in modes],
    )
    args.output.write_text(json.dumps(data, indent=2), encoding="utf8")
