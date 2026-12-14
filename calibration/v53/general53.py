"""Prespecified model checks without optimization or changes to the primary live panel."""

from learn53 import *
from collections import Counter


@torch.no_grad()
def test(device):
    if device == "cpu":
        torch.set_num_threads(2)
    lo, core, net = branch(device)
    with np.load(OUT / "training/test-samples.npz") as z:
        bank = tuple(torch.tensor(z[str(i)], device=device) for i in range(len(z.files)))
    rows = []
    for name, ix in [
        ("all", torch.arange(len(bank[0]), device=device)),
        ("one_side", (bank[3][:, 6, 0] == 0).nonzero().flatten()),
        ("two_sides", (bank[3][:, 6, 0] > 0).nonzero().flatten()),
        ("cooldown", (bank[0][:, L.DCD] > 0).nonzero().flatten()),
        ("available", (bank[0][:, L.DCD] == 0).nonzero().flatten()),
        ("no_shots", torch.arange(len(bank[0]), device=device)),
        ("velocity_85", torch.arange(len(bank[0]), device=device)),
        ("velocity_115", torch.arange(len(bank[0]), device=device)),
    ]:
        b = take(bank, ix)
        if name == "no_shots":
            b[3].zero_()
        if name.startswith("velocity"):
            b[3][:, :, 4:6] = (b[3][:, :, 4:6] * float(name.split("_")[1]) / 100).round().int()
        result = []
        for arm in ["all", "all_rule", "neural", "masked"]:
            score = rollout(b, lo, core, net, arm, device)
            rows.append(dict(group=name, arm=arm, **score))
            result.append(score)
        assert result[0] == result[3]
        if name == "no_shots":
            assert result[0] == result[1] == result[2]
        print(name, len(ix), [(s["keeper"], s["melee"], s["unhurt"]) for s in result], flush=True)
    return rows


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        csvout(OUT / "generalization.csv", test("cuda"))
