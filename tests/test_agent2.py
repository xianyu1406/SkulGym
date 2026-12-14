import json
from pathlib import Path

import numpy as np
import pytest
import torch

from skulgym.agent2 import SkulAgent2
from skulgym.duel.env import Duel
from skulgym.duel.signals import inference

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_agent2_rollout(device):
    if device == "cuda" and not torch.cuda.is_available():
        pytest.skip("requires CUDA")
    path = ROOT / "reports-v4/model/actor.npz"
    valid = json.loads((ROOT / "configs/v4/exams.json").read_text(encoding="utf8"))["validation"]
    env = Duel(valid, len(valid), device=device, auto=False)
    obs = env.reset(torch.arange(len(valid), device=device))
    before = torch.get_rng_state()
    net = SkulAgent2(path, device)
    assert torch.equal(before, torch.get_rng_state())
    with np.load(path, allow_pickle=False) as w:
        expected = inference(dict(w), obs.cpu().numpy())
    np.testing.assert_allclose(net.actor(obs).cpu().numpy(), expected, atol=1e-5)
    assert np.array_equal(net(obs).cpu().numpy(), expected.argmax(-1))
    with pytest.raises(ValueError, match="72"):
        net(obs[:, :36])
    clean = torch.zeros(len(valid), device=device, dtype=torch.bool)
    for _ in range(90):
        obs, _, _, _, info = env.step(net(obs))
        clean |= info["clean"]
    assert clean.all()
