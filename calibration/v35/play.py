"""Run the deployed weights in closed loop over all nine held-out simulator conditions."""

import argparse

import torch
from plan import HELD

from skulgym.agent import SkulAgent
from skulgym.first_hit.interface import OUTCOMES
from skulgym.first_hit.task import FirstHit


@torch.inference_mode()
def run(device):
    env = FirstHit(HELD, len(HELD), device=device, auto=False)
    actor = SkulAgent.load(device=device)
    obs = env.reset(torch.arange(len(HELD), device=device))
    status = torch.zeros_like(env.age)
    for _ in range(24):
        obs, _, _, _, info = env.step(actor.classes(obs))
        status += info["status"]
    for spec, frames, code in zip(HELD, env.age.tolist(), status.tolist(), strict=True):
        print(spec["name"], OUTCOMES[code], frames)
    print(f"success {int((status == 1).sum())}/{len(HELD)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    run(parser.parse_args().device)
