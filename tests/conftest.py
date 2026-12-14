import pytest
import torch

from skulgym import Rules, SkulGym
from skulgym.native import LIB

TARGETS = ["warp-cpu"]
if torch.cuda.is_available():
    TARGETS.append("warp-cuda")
if LIB.exists():
    TARGETS.append("rust-cpu")


@pytest.fixture(params=TARGETS)
def arena(request):
    backend, device = request.param.split("-")

    def make(n=1, **kw):
        settings = {"repeat": 1, "spawn_jitter": 0, "chase_ticks": 2000, "boss_speed": 0} | kw
        return SkulGym(n, device, backend=backend, config=Rules(**settings), threads=4)

    return make


def play(e, a=0, ticks=1):
    x = torch.full((e.num_envs,), a, device=e.device, dtype=torch.int64)
    for _ in range(ticks):
        result = e.step(x)
    return result
