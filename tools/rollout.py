"""Small model-free rollout. Writes directly to persistent PyTorch buffers."""

import argparse

import torch

from skulgym import SkulGym


@torch.no_grad()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--size", type=int, default=4096)
    parser.add_argument("--steps", type=int, default=128)
    args = parser.parse_args()
    env = SkulGym(args.size, args.device, seed=42, reuse_buffers=True)
    generator = torch.Generator(device=env.device).manual_seed(11)

    def buffer(*dims, dtype=torch.float32):
        return torch.empty((args.steps, env.num_envs, *dims), dtype=dtype, device=env.device)

    obs = buffer(env.obs_dim)
    act = buffer(dtype=torch.int64)
    rewards = buffer()
    done = buffer(dtype=torch.bool)
    timeouts = buffer(dtype=torch.bool)
    rejected = buffer(dtype=torch.bool)
    scores = torch.empty_like(env.action_mask, dtype=torch.float32)
    for j in range(args.steps):
        obs[j].copy_(env.obs)
        scores.uniform_(generator=generator)
        scores.masked_fill_(~env.action_mask, -1)
        torch.argmax(scores, dim=-1, out=env.actions)
        act[j].copy_(env.actions)
        _, r, t, u, info = env.step(env.actions)
        rewards[j].copy_(r)
        done[j].copy_(t)
        timeouts[j].copy_(u)
        rejected[j].copy_(info["rejected"])
        # A value network should bootstrap u from info["final_observation"] here.
    assert not rejected.any() and torch.isfinite(obs).all() and torch.isfinite(rewards).all()
    print(
        "obs",
        tuple(obs.shape),
        obs.device,
        "actions",
        tuple(act.shape),
        "episodes",
        int((done | timeouts).sum()),
        "mean_reward",
        float(rewards.mean()),
    )


if __name__ == "__main__":
    main()
