"""Joint melee and ranged arena. The specialized code is limited to the flat, reachable training distribution."""

from .core import Engine, L, ROOT, CODES
from .utility import score
from ..mob.env import Mob
from ..mob.core import prepare as player_bank
from ..agent5 import SkulAgent5
import torch


def load_actor(device):
    return SkulAgent5(ROOT / "reports-v5/model/agent.pt", device).actor


def setup(cases, device, backend="warp", cap=4, seed=541):
    bank = player_bank([{**c, "keys": []} for c in cases], device, backend, cap, seed)
    e = Engine(len(cases), device, backend, 1, seed, capacity=cap)
    e.s.copy_(bank[0])
    e.s[:, L.FACE] = e.s[:, L.INTENT] = 1
    e.w[:, :8] = bank[1][:, :8]
    e.entities[:, :, :16] = bank[1][:, 8:].reshape(-1, cap, 16)
    extra = []
    for case in cases:
        fields = []
        for a in sorted(case["actors"], key=lambda a: a["id"]):
            k = a["family"]
            half, reach, wind, duration, stride = {
                1: (750, 1600, 45, 106, 40),
                2: (427, 1660, 45, 88, 200),
                3: (534, 7150, 60, 121, 0),
            }[k]
            fields.append(
                [
                    k,
                    half,
                    reach,
                    a.get("wind", wind),
                    duration,
                    a.get("damage", 7),
                    stride,
                    0,
                    0,
                    0,
                    0,
                    0,
                ]
            )
        extra.append(fields + [[0] * 12] * (cap - len(fields)))
    e.entities[:, :, 16:] = torch.tensor(extra, dtype=torch.int32, device=device)
    e.lock()
    size = max(len(q.get("keys", [])) for q in cases)
    if size:
        seq = torch.tensor(
            [q.get("keys", []) + [0] * (size - len(q.get("keys", []))) for q in cases],
            device=device,
        )
        valid = torch.tensor([len(q.get("keys", [])) for q in cases], device=device)
        for j in range(size):
            e.tick(seq[:, j], (valid > j).int())
    e.lock()
    return e.save()


class Ground(Mob):
    def __init__(
        self,
        bank,
        n=None,
        device="cuda",
        backend="warp",
        auto=False,
        seed=542,
        horizon=720,
        repeat=4,
    ):
        n = n or len(bank[0])
        cap = (bank[1].size(1) - 8) // 28
        # Allocate the original player's clock/history buffers, then install the extended engine.
        super().__init__(
            n=n,
            bank=(bank[0], bank[1][:, : 8 + cap * 16], bank[2]),
            device=device,
            backend="warp",
            auto=auto,
            seed=seed,
            horizon=horizon,
            repeat=repeat,
        )
        self.engine = Engine(n, device, backend, repeat, seed, capacity=cap)
        self.bank = bank
        self._reset(torch.arange(n, device=device) % len(bank[0]))

    def parts(self):
        head, rows, aux = super().parts()
        a = self.engine.entities
        hp = torch.where(a[:, :, 16] == 3, 21.0, torch.where(a[:, :, 16] == 2, 31.0, 41.0))
        rows[:, :, 1] = a[:, :, 9] / hp * rows[:, :, 0]
        # Map the visible fraction of the telegraph to the legacy V5 feature scale.
        wind = (
            (a[:, :, 2] > 0)
            & (a[:, :, 2] <= torch.where(a[:, :, 16] == 3, 60, 45))
            & (rows[:, :, 0] > 0)
        )
        u = a[:, :, 2] / torch.where(a[:, :, 16] == 3, 60, 45)
        rows[:, :, 6] = wind
        rows[:, :, 7] = wind * u
        rows[:, :, 8] = wind & (u >= 34 / 45)
        rows[:, :, 9] = wind & (u >= 42 / 45)
        return head, rows, aux


def opponents(e):
    a = e.engine.entities
    s = e.engine.s
    dx = (a[:, :, 8] - s[:, L.X, None]) / 1000
    z = torch.zeros_like(dx)
    rel = dx.sign()
    v = (a[:, :, 9] > 0) & (a[:, :, 12] > 0) & (a[:, :, 11] > 0)
    obs = torch.stack(
        (
            dx,
            z,
            a[:, :, 9],
            a[:, :, 4],
            a[:, :, 2],
            torch.where(a[:, :, 16] == 3, 60, 45),
            a[:, :, 17] / 1000,
            a[:, :, 16],
            z - 1,
            z,
            v,
            z + 0.38,
            a[:, :, 13] / 1000,
            z + 1,
        ),
        2,
    )
    player = torch.stack(
        [
            s[:, L.FACE],
            s[:, L.DCD],
            (s[:, L.DASH] > 0) * 4.0,
            (s[:, L.MODE] == 1) | (s[:, L.MODE] == 2),
        ],
        1,
    )
    return obs, player, v


def select(e, weights, mode):
    obs, player, v = opponents(e)
    slot = e.engine.slots.long()
    current = (e.columns == slot[:, None]) & (e.time[:, None] > 0) & (e.age[:, None] > 0)
    u, f, eta, alert = score(obs, player, current, weights, torch)
    dist = obs[:, :, 0].abs().masked_fill(~v, 1.0e4)
    closest = dist.argmin(1)
    far = (dist - 100 * (obs[:, :, 7] == 3).float()).argmin(1)
    win = u.argmax(1)
    gap = u.gather(1, win[:, None])[:, 0] - u.gather(1, slot.clamp_min(0)[:, None])[:, 0]
    urgent = alert.gather(1, win[:, None])[:, 0] >= 0.72
    hold = (current & v).any(1)
    move = (~hold) | urgent | ((gap >= weights[:, 10]) & (e.age >= weights[:, 11]))
    win = torch.where(move, win, slot)
    win = torch.where(mode == 1, torch.where(hold, slot, closest), win)
    win = torch.where(mode == 2, closest, win)
    win = torch.where(mode == 3, far, win)
    win = torch.where(e.done | ~v.any(1), slot, win)
    changed = (slot != win) & hold
    e.engine.slots.copy_(win)
    e.age.masked_fill_(changed, 0)
    return changed, win, obs


def policy(e, weights, mode, actor, forced=None):
    previous = e.engine.slots.clone()
    sw, win, obs = select(e, weights, mode)
    if forced is not None:
        win = torch.where((e.time == 0) & (forced >= 0), forced, win)
        e.engine.slots.copy_(win)
    x = e.observe("urgent")
    a = actor(x[:, :80]).argmax(1)
    active = ~e.done
    dx = obs[:, :, 0].gather(1, win.clamp_min(0)[:, None])[:, 0]
    distance = dx.abs()
    ranged = e.engine.entities[:, :, 16] == 3
    isarcher = ranged.gather(1, win.clamp_min(0)[:, None])[:, 0]
    # The same navigation and emergency guard is applied to every controller.
    steering = torch.where(dx > 0, 2, 1)
    ready = x[:, 3] > 0
    dash = x[:, 2] > 0
    a = torch.where((distance > 1.60) & ~dash, steering, a)
    a = torch.where((distance > 3.1) & (dx * x[:, 1] > 0) & ready & ~dash, steering + 6, a)
    live = e.engine.entities
    arrow_dx = (live[:, :, 23] - e.engine.s[:, L.X, None]) / 1000
    impact = -arrow_dx / (live[:, :, 24].float() / 1000 + 1e-8)
    incoming = ((live[:, :, 25] > 0) & (impact >= 0) & (impact <= 8)).any(1)
    delta = torch.where(ranged, 60, 45) - live[:, :, 2]
    line = (-obs[:, :, 0] - 0.067) * obs[:, :, 3]
    danger = (
        (live[:, :, 9] > 0)
        & (live[:, :, 2] > 0)
        & (delta >= 0)
        & (delta <= 7)
        & ~ranged
        & (line >= -0.6)
        & (line <= 1.7)
    ).any(1)
    a = torch.where((incoming | danger) & ready & ~dash, 6, a)
    a = torch.where(incoming & dash & (a >= 3) & (a <= 5), 0, a)
    return a, sw, win


def step(e, actor, theta, mode, forced=None):
    a, sw, slot = policy(e, theta, mode, actor, forced)
    age = e.time.clone()
    active = ~e.done
    _, _, timeout, m = e.advance(a)
    return torch.stack(
        [
            m["won"],
            m["clean"],
            m["loss"],
            m["elapsed"],
            m["miss"],
            m["requested"],
            m["dash"],
            sw,
            m["kills"],
            timeout,
            m["damage"],
            m["loss"] * (age < 64),
            m["damage"] * (age < 64),
            active * (a == 0),
            ((m["kills"] > 0) & (e.deaths == m["kills"])) * (age + m["elapsed"]),
            (m["requested"] & ~m["dash"]),
        ],
        1,
    )


FIELDS = "win clean loss frames miss request dash switches kills timeout dealt loss64 deal64 idle first_window rejected".split()
