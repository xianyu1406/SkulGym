"""CUPTI operator timings, separate from the wall-clock benchmark."""

import argparse
from pathlib import Path

import torch
from torch.profiler import ProfilerActivity, profile

from skulgym import SkulGym


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("reports/profile.txt"))
    parser.add_argument("--size", type=int, default=4096)
    parser.add_argument("--steps", type=int, default=256)
    args = parser.parse_args()
    with args.out.open("w", encoding="utf-8") as f:
        for label in ["owned", "reuse", "inplace"]:
            env = SkulGym(args.size, reuse_buffers=label != "owned", seed=20261212)
            bank = (
                torch.randint(15, (64, args.size), generator=torch.Generator().manual_seed(42))
                .cuda()
                .unbind()
            )
            env.actions.copy_(bank[0])

            def run(n, label=label, env=env, bank=bank):
                for i in range(n):
                    env.step(env.actions if label == "inplace" else bank[i % len(bank)])
                torch.cuda.synchronize()

            run(256)
            with profile(activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA]) as p:
                run(args.steps)
            print(f"{label}  n={args.size}  calls={args.steps}  rules={env.rule_hash}", file=f)
            print(
                p.key_averages().table(
                    sort_by="self_cuda_time_total", row_limit=20, max_name_column_width=65
                ),
                file=f,
            )
            f.flush()


if __name__ == "__main__":
    main()
