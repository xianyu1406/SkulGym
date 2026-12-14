"""Fast device-only hierarchical decisions on the fixed Twin transition."""

import torch
from common51 import CFG, OUT, OLD, verify_low, read
from batch5 import prepare, gather, join, legal, L
from skulgym.priority.env import Priority, alternatives, pair_features, margin_for
from skulgym.priority.network import Selector
from skulgym.agent5 import SkulAgent5
from calibration.v4.train import FastStep


def low_actor(device):
    p = verify_low()
    net = SkulAgent5(OLD / "model/agent.pt", device).actor
    for i, k in enumerate((0, 2, 4)):
        for j, key in (("weight", "w"), ("bias", "b")):
            assert torch.equal(getattr(net[k], j).cpu(), torch.from_numpy(p[key + str(i)]))
    assert not any(w.requires_grad for w in net.parameters())
    return net


def high_actor(path, device):
    h = Selector()
    h.load_state_dict(torch.load(path, weights_only=True, map_location="cpu")["net"])
    return h.to(device).eval()


def validation_bank(device):
    q = read(CFG / "val.json")
    b = join([prepare(q, device, seed=s) for s in (12168, 38142, 76213, 12741)])
    return gather(b, legal(b).nonzero().flatten())


def greedy(high, obs, age, opening, margin=0.0, opening_only=False):
    if isinstance(high, str):
        if high == "near":
            return torch.zeros_like(opening)
        if high == "far":
            return opening
        if high == "nearest_live":
            return obs[:, 27] < obs[:, 15]
        if high == "low_hp":
            return obs[:, 25] < obs[:, 13]
        if high == "warning":
            return (obs[:, 31] * obs[:, 30] * obs[:, 34]) > (obs[:, 19] * obs[:, 18] * obs[:, 22])
        raise KeyError(high)
    v = high.scorer(pair_features(obs, opening, age)).squeeze(-1)
    vote = v[:, 1] > v[:, 0] + margin_for(obs, opening, age, margin)
    return (vote & opening) if opening_only else vote


class Batch:
    def __init__(self, bank, n=None, device="cuda", auto=False, seed=714, graph=True):
        self.device = device
        self.bank = bank
        self.n = len(bank[0]) if n is None else n
        self.env = Priority(
            [], self.n, device=device, bank=bank, seed=seed, auto=auto, repeat=4, horizon=720
        )
        self.ix = torch.arange(self.n, device=device)
        self.step = FastStep(self.env, graph and device == "cuda")
        self.low = low_actor(device)

    @torch.no_grad()
    def play(self, high, margin=0.0, opening_only=False):
        e = self.env
        x = e.reset(self.ix)
        total = torch.zeros(self.n, 14, device=self.device, dtype=torch.long)
        for j in range(180):
            opening = e.time == 0
            vote = greedy(high, x, e.age, opening, margin, opening_only)
            before = self.low(x).argmax(1)
            active = e.choose(vote)
            key = self.low(e.obs).argmax(1)
            x, _, _, _, m = self.step(key)
            valid = m["elapsed"] > 0
            log = m["log"]
            total += torch.stack(
                [
                    m["killed"],
                    m["clean"],
                    m["loss"],
                    m["elapsed"],
                    m["miss"],
                    (log[:, :, 7] > 0).sum(1),
                    (key >= 6) & valid,
                    (log[:, :, 6] == 7).sum(1),
                    active,
                    active & (key == before),
                    m["switched"],
                    (log[:, :, 15].gt(0) & log[:, :, 26].gt(0)).sum(1),
                    opening & vote,
                    ((key >= 3) & (key < 6)) & valid,
                ],
                1,
            )
            if j % 20 == 19 and bool(e.done.all()):
                break
        return total


def statistics(y):
    k = dict(
        zip(
            "kills clean loss elapsed miss casts dash_req dash active unchanged forced multi far_start attacks".split(),
            y.sum(0).tolist(),
            strict=True,
        )
    )
    t = y[:, 3].float()
    return dict(
        n=len(y),
        **k,
        worst=int(y[:, 2].max()),
        median=float(torch.quantile(t, 0.5)),
        p95=round(float(torch.quantile(t, 0.95)), 3),
        mean=float(t.mean()),
        cost=int((y[:, 3] + 7 * y[:, 4] + y[:, 6] + y[:, 9]).sum()),
    )


def rank(t):
    return (t["kills"], t["clean"], -t["loss"], -t["worst"], -round(t["p95"], 1), -t["cost"])
