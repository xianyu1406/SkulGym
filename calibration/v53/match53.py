"""Per-entity event alignment. Commands are shared only in the explicitly marked open-loop experiments."""

from roll53 import *
from capture_audit53 import portable
from audit52 import danger, body
from score52 import damage
from flight53 import load_phase
from collections import defaultdict


def to_bank(states, bank, device):
    # A single boundary correction, never consulted after control starts.
    s, w, slot, orbs, k, c, p, elapsed = (x.clone() for x in bank)
    packed = []
    for r in states:
        q = r["start"]
        out = []
        for idx in range(8):
            u = q["actors"][idx] if idx < len(q["actors"]) else None
            out.append(
                [
                    round(1000 * (u["x"] - q["x"])),
                    round(u["hp"]),
                    int(u["face"]),
                    u["phase"],
                    int(u["hit"]),
                ]
                if u
                else [0] * 5
            )
        packed.append(out)
    values = torch.tensor(packed, device=device, dtype=torch.int32)
    a = w[:, 8:].view(len(states), 8, 16)
    a[:, :, 8] = torch.where(values[:, :, 1] > 0, s[:, L.X, None] + values[:, :, 0], a[:, :, 8])
    a[:, :, 9] = values[:, :, 1]
    a[:, :, 4] = values[:, :, 2]
    a[:, :, 2] = values[:, :, 3]
    a[:, :, 3] = torch.where(values[:, :, 4] > 0, a[:, :, 3].clamp_min(1), 0)
    a[:, :, 1].masked_fill_(a[:, :, 2] > 0, 0)
    # Actor state only, no flight samples or future labels.
    return s, w, slot, orbs, k, c, p, elapsed


@torch.no_grad()
def same_input(bank, data, device, backend="warp"):
    env = Volley(bank, device, backend, repeat=1)
    steps = [len(r["frames"]) for r in data]
    width = max(steps)
    commands = torch.tensor(
        [[f["code"] for f in r["frames"]] + [0] * (width - n) for r, n in zip(data, steps)],
        device=device,
        dtype=torch.long,
    )
    n = torch.tensor(steps, device=device)
    out = []
    ev = []
    init = opening(tuple(v.cpu().numpy() for v in bank[:3]))
    for j in range(width):
        out.append(env.engine.tick(commands[:, j], (n > j).int()).clone())
        ev.append(env.engine.receipt.clone())
    env.engine.check()
    return np.concatenate([init[:, None], torch.cat(out, 1).cpu().numpy()], 1), torch.stack(
        ev, 1
    ).cpu().numpy()


def stream_plan(record, assignment):
    v = assignment | dict(
        variant=int(record["spawn"][0] < 3.73)
        if record["seed"] == 17
        else int(record["spawn"][1] > 12.125)
    )
    return v


def truth(r):
    x = np.zeros((1 + len(r["frames"]), 113), dtype=np.int32)
    for j, f in enumerate([r["start"], *r["frames"]]):
        x[j, [0, 1, 2, 4, 5, 8, 11, 14]] = [
            1,
            f.get("code", 0),
            round(f["x"] * 1000),
            round(f["hp"]),
            f["face"],
            f.get("safe", 0),
            f.get("focus", 0),
            f["cd"],
        ]
        for k, o in enumerate(f["actors"]):
            pos = 17 + 12 * k
            if o:
                x[j, pos : pos + 4] = round(o["x"] * 1000), round(o["hp"]), o["phase"], o["face"]
            if not j:
                continue
            contacts = [u for u in f["contacts"] if u[0] == k]
            prior = x[j - 1, pos + 2]
            x[j, pos + 4 : pos + 10] = [
                round(f["dealt"][k]),
                k in f["casts"],
                bool(contacts),
                any(u[3] for u in contacts),
                round(sum(u[2] for u in contacts)),
                0 < prior < 45
                and f["dealt"][k] > 0
                and k not in f["casts"]
                and not (0 < x[j, pos + 2] <= 45),
            ]
            x[j, pos + 11] = k in f["killed"]
    return x


def events(x, k, kind):
    a = x[:, 17 + 12 * k : 29 + 12 * k]
    alive = a[:, 1] > 0
    wind = (a[:, 2] > 0) & (a[:, 2] <= 45) & alive
    if kind == "wind":
        bits = wind[1:] & ~wind[:-1]
    elif kind == "turn":
        bits = (a[1:, 3] != a[:-1, 3]) & alive[:-1] & alive[1:]
    elif kind == "reengage":
        hit = np.maximum.accumulate(np.where(a[:, 4] > 0, np.arange(len(a)), -1))
        bits = (wind[1:] & ~wind[:-1]) & (hit[:-1] >= 0)
    elif kind == "lock":
        bits = wind[1:] & ~wind[:-1]
        return [(int(j + 1), int(a[j + 1, 3])) for j in np.flatnonzero(bits)]
    else:
        bits = a[1:, dict(strike=5, contact=6, interrupted=9, damage=8, received=4)[kind]] > 0
    return [(int(j + 1), 0) for j in np.flatnonzero(bits)]


def pair_events(left, right):
    left = list(left)
    right = list(right)
    # Sorted monotone matching, one event per side, never exceed two ticks.
    delays = []
    lost = 0
    for x, d in left:
        possible = [(abs(x - y), i) for i, (y, w) in enumerate(right) if d == w and abs(x - y) <= 2]
        if possible:
            _, i = min(possible)
            delays.append(right.pop(i)[0] - x)
        else:
            lost += 1
    return delays, lost, len(right)


def strict_frames(x):
    return cover(x[:-1]) & (x[1:, 0] > 0)


def first(vals):
    k = np.flatnonzero(vals)
    return int(k[0]) + 1 if len(k) else None


def compare(r, live, x, ev, origin, label, phase, per_actor):
    n = min(len(live), len(x))
    x = x[:n].copy()
    x[:, 2] -= origin
    x[:, 17::12] -= origin
    live = live[:n]
    tag = dict(
        phase=phase,
        variant=label,
        seed=r["seed"],
        id=r["id"],
        name=r["name"],
        rep=r["rep"],
        arm=r["arm"],
    )
    wind_error = []
    div = []
    gap = []
    sim_gap = []
    for k in range(len(r["ids"])):
        q = tag | dict(slot=k, goal=int(k < 3))
        for kind in (
            "wind",
            "lock",
            "turn",
            "interrupted",
            "strike",
            "contact",
            "received",
            "reengage",
        ):
            real = events(live, k, kind)
            sim = events(x, k, kind)
            dt, miss, more = pair_events(real, sim)
            q.update(
                {
                    kind + "_tp": len(dt),
                    kind + "_fn": miss,
                    kind + "_fp": more,
                    kind + "_abs": sum(map(abs, dt)),
                    kind + "_shift": sum(dt),
                    kind + "_first_live": real[0][0] if real else None,
                    kind + "_first_sim": sim[0][0] if sim else None,
                }
            )
            if kind == "wind" and k < 3:
                gap.extend(p[0] for p in real)
                sim_gap.extend(p[0] for p in sim)
        ix = 17 + 12 * k
        a = live[:, ix : ix + 4]
        b = x[:, ix : ix + 4]
        ok = (a[:, 1] > 0) & (b[:, 1] > 0)
        warn = lambda u: (u[:, 2] > 0) & (u[:, 2] <= 45)
        different = warn(a) != warn(b)
        q["ticks"] = int(ok.sum())
        q["dx_sum"] = int(np.abs((a[:, 0] - live[:, 2]) - (b[:, 0] - x[:, 2]))[ok].sum())
        q["direction_error"] = int(((a[:, 3] != b[:, 3]) & ok).sum())
        q["wind_error"] = int((different & ok).sum())
        q["first_wind_disagree"] = first(different[1:] & ok[1:])
        q["first_face_disagree"] = first((a[1:, 3] != b[1:, 3]) & ok[1:])
        per_actor.append(q)
        if k < 3:
            wind_error.append(different)

    def difference(g):
        # Inter-onset intervals aggregated over the three independently identified actors.
        return np.diff(sorted(g)).tolist() if len(g) > 1 else []

    both = strict_frames(live)
    predicted = strict_frames(x)
    firings = sorted(
        {
            (e["tick"], int(e["x"] > 0))
            for e in r["triggers"]
            if e["kind"] == "fire" and 0 < e["tick"] < n
        }
    )
    predicted_fires = [(int(j) + 1, int(k)) for j, k in zip(*np.nonzero(ev[: n - 1, :2]))]
    shifts, miss, extra = pair_events(firings, predicted_fires)
    hurt = first(ev[: n - 1, 5] > 0)
    return tag | dict(
        length=n - 1,
        first_key=first(x[1:, 1] != live[1:, 1]),
        first_position=first(np.abs(x[1:, 2] - live[1:, 2]) > 20),
        first_wind=first(np.stack(wind_error).any(0)[1:]),
        first_coverage=first(both != predicted),
        dx_sum=int(np.abs(live[1:, 2] - x[1:, 2]).sum()),
        coverage_live=int(both.sum()),
        coverage_sim=int(predicted.sum()),
        overlap=int((both & predicted).sum()),
        live_gaps=difference(gap),
        sim_gaps=difference(sim_gap),
        fire_match=len(shifts),
        fire_missing=miss,
        fire_extra=extra,
        fire_error=sum(map(abs, shifts)),
        first_keeper_hurt=hurt,
        launch_count=len(predicted_fires),
        contacts=int(ev[: n - 1, 3].sum()),
        keeper=int(ev[: n - 1, 5].sum()),
    )
