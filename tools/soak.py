"""A seeded long run, then exact re-execution with a different launch geometry."""

import argparse
import hashlib
import json
from pathlib import Path

import torch

from skulgym import SkulGym
from skulgym import layout as L


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=4096)
    parser.add_argument("--steps", type=int, default=32768)
    parser.add_argument("--out", type=Path, default=Path("reports/soak.json"))
    args = parser.parse_args()
    n = args.size
    actions = (
        torch.randint(15, (512, n), generator=torch.Generator().manual_seed(9527)).cuda().unbind()
    )
    results = []
    baseline = None
    for block in (128, 64):
        e = SkulGym(n, "cuda", seed=20261212, reuse_buffers=True, block_dim=block)
        c = e.config
        sample = []
        checks = torch.empty(((args.steps + 255) // 256, 6), dtype=torch.bool, device=e.device)
        ticks = torch.zeros(n, dtype=torch.int64, device=e.device)
        episodes = torch.zeros_like(ticks)
        for j in range(args.steps):
            obs, _r, t, u, info = e.step(actions[j % len(actions)])
            ticks.add_(info["physics_steps"])
            episodes.add_(t | u)
            if (j + 1) % 256 == 0 or j == args.steps - 1:
                s = e.state
                checks[len(sample)].copy_(
                    torch.stack(
                        [
                            torch.isfinite(obs).all(),
                            (
                                (s[:, L.X] >= c.player_half)
                                & (s[:, L.X] <= c.width - c.player_half)
                            ).all(),
                            ((s[:, L.Y] >= 0) & (s[:, L.Y] <= c.height - c.player_h)).all(),
                            ((s[:, L.HP] > 0) & (s[:, L.BHP] > 0) & (s[:, L.TIMER] > 0)).all(),
                            (ticks == s[:, L.TOTAL]).all(),
                            (episodes == s[:, L.EP]).all(),
                        ]
                    )
                )
                sample.append(torch.cuda.memory_allocated())
        torch.cuda.synchronize()
        assert checks.all()
        final = e.state.cpu().contiguous()
        if baseline is None:
            baseline = final
        else:
            assert torch.equal(baseline, final)
        data = {
            "block": block,
            "rule_hash": e.rule_hash,
            "decisions": args.steps * n,
            "physics_ticks": ticks.sum().item(),
            "completed": episodes.sum().item(),
            "checks": len(checks),
            "min_allocated": min(sample),
            "max_allocated": max(sample),
            "state_sha256": hashlib.sha256(final.numpy().tobytes()).hexdigest(),
        }
        results.append(data)
        print(data, flush=True)
        del e, obs, _r, t, u, info, s, checks, ticks, episodes
    args.out.write_text(json.dumps({"runs": results, "equal": True}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
