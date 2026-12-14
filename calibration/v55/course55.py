"""Procedural, mirrored geometry stress tests. Open-loop ablations only. Never a live policy."""

from common55 import *
from skulgym.room.passage import Passage
from skulgym.room.passage import LIB
from skulgym import layout as L
import torch
import time

GROUPS = ["intermediate", "underpass", "jump_window"]


def layout(n, seed=55009, ticks=156):
    if n % 6:
        raise ValueError("need balanced control pairs")
    rng = np.random.default_rng(seed)
    m = n // 2
    g = np.repeat(np.arange(3), m // 3)
    side = rng.choice([-1, 1], m)
    ledge = rng.integers(2680, 3250, m)
    margin = rng.integers(390, 1140, m)
    centre = rng.integers(2450, 3490, m)
    target = centre + rng.integers(2630, 3430, m)
    elev = ledge + rng.integers(2630, 3270, m)

    def rect(left, right):
        return (np.where(side > 0, left, -right) + 12000, np.where(side > 0, right, -left) + 12000)

    a, b = rect(centre - 950, centre + 950)
    c, d = rect(target - 1000, target + 1100)
    start, end = rect(-2700, margin)
    near, far = rect(margin, margin + 1450)
    tiles = np.zeros((m, 2, 4), np.int32)
    boxes = np.zeros((m, 1, 4), np.int32)
    tiles[:, 0] = np.stack([a, b, ledge, np.ones(m)], 1)
    tiles[g == 0, 1] = np.stack([c, d, elev, np.ones(m)], 1)[g == 0]
    tiles[g == 1, 0] = np.stack([start, end, elev, np.ones(m)], 1)[g == 1]
    boxes[g == 1, 0] = np.stack([near, far, elev - rng.integers(1000, 2200, m), elev + 6000], 1)[
        g == 1
    ]
    # First half is a failure hypothesis and second half changes one mechanism.
    codes = np.zeros((ticks, 2 * m), np.int64)
    direction = np.where(side > 0, 2, 1)

    def branch(v):
        time = np.arange(ticks)[:, None]
        move = (g == 0) & (time < np.rint(centre / 83.33)) | (g == 0) & (time >= 76) & (
            time < 76 + np.rint((target - centre) / 83.33)
        )
        if not v:
            move[:] = False
        move |= (g == 1) & (time >= 2) & (time < 70)
        move |= (g == 2) & (time < np.rint(centre / 83.33))
        row = move * direction
        for t in (0, 20, 76, 96):
            row[t, g == 0] += 3
        if v:
            row[0, g == 1] = 96
        else:
            row[0, g == 1] = 3
            row[20, g == 1] += 3
        for t in (0, 20):
            row[t, g == 2] += 3
        if not v:
            row[12, g == 2] += 9
        return row

    codes[:, :m] = branch(False)
    codes[:, m:] = branch(True)
    params = np.stack([g, side, ledge, centre, target, elev, margin], 1)
    return tuple(np.concatenate((a, a)) for a in (tiles, boxes, params)) + (codes,)


def diagnostic(n=1536, seed=55009, dev="cpu", backend="warp", cross=False):
    tiles, boxes, p, codes = layout(n, seed)
    paths = [(dev, backend)]
    if cross:
        paths = [("cpu", "rust"), ("cpu", "warp"), ("cuda", "warp")]
    sims = []
    for d, b in paths:
        s = Passage(tiles, boxes, d, b)
        s.s[:, L.Y] = torch.as_tensor(
            np.where(p[:, 0] == 1, p[:, 5], 0), device=d, dtype=torch.int32
        )
        s.s[:, L.GROUND] = 1
        s.s[:, L.JUMPS] = 2
        s.s[:, L.FACE] = s.s[:, L.INTENT] = torch.as_tensor(p[:, 1], device=d, dtype=torch.int32)
        sims.append(s)
    inputs = [torch.tensor(codes, device=s.s.device, dtype=torch.int64) for s in sims]
    init = [s.save() for s in sims]
    events = []
    for t in range(len(codes)):
        for s, q in zip(sims, inputs):
            s.tick(q[t])
        for peer in sims[1:]:
            assert torch.equal(sims[0].s, peer.s.cpu()), t
            assert torch.equal(sims[0].contact, peer.contact.cpu()), t
        events.append(sims[0].s[:, [L.X, L.Y, L.GROUND, L.MODE, L.JUMPS]].clone())
    end = sims[0].s.clone()
    sims[0].restore(init[0])
    for keys in inputs[0].unbind(0):
        sims[0].tick(keys)
    assert torch.equal(sims[0].s, end)
    trace = torch.stack(events).cpu().numpy()
    state = trace[-1]
    group = p[:, 0]
    dx = (state[:, 0] - 12000) * p[:, 1]
    y = state[:, 1]
    success = (state[:, 2] == 1) & np.where(
        group == 0,
        y == p[:, 5],
        np.where(group == 1, (dx > p[:, 6] + 1600) & (y == 0), y == p[:, 2]),
    )
    rows = []
    for i, name in enumerate(GROUPS):
        for v in (0, 1):
            subset = (group == i) & ((np.arange(n) >= n // 2) == v)
            rows.append(
                dict(
                    pattern=name,
                    variant="modified" if v else "reference",
                    n=int(subset.sum()),
                    arrived=int(success[subset].sum()),
                    peak=round(
                        float(
                            np.mean(trace[:, subset, 1].max(0) - np.where(i == 1, p[subset, 5], 0))
                        ),
                        1,
                    ),
                    travel=round(float(dx[subset].mean()), 1),
                )
            )
    return rows, dict(
        params=p, actions=codes, result=trace, tiles=tiles, suspended=boxes, success=success
    )


def replay_observed(cross=False):
    # Direct V5.4 R-002 and development-only D2 commands, centred at each takeoff.
    # Flat base isolates motion. No policy or collision labels are used to drive these traces.
    out = []
    for p, name, start, stop in [
        (V54 / "R/0002.jsonl.gz", "R002", 2200, 3800),
        (OUT / "D2/0000.jsonl.gz", "D2", 2700, 3750),
    ]:
        frames = [q for q in stream(p) if q["kind"] == "frame"]
        clips = [
            j
            for j in range(start, min(stop - 45, len(frames) - 45))
            if 3 <= frames[j]["key"] <= 5 and frames[j - 1]["state"]["grounded"]
        ]
        sim = Passage([[[0, 0, 0, 0]]] * len(clips), [[[0, 0, 0, 0]]] * len(clips), "cpu")
        positions = []
        for k in range(42):
            sim.tick(torch.tensor([frames[j + k]["key"] for j in clips]))
            positions.append(sim.s[:, L.Y].numpy().copy() / 1000)
        for idx, j in enumerate(clips):
            src = frames[j - 1]["state"]
            ys = [frames[j + k]["state"]["footY"] - src["footY"] for k in range(42)]
            x = np.asarray(positions)[:, idx]
            out.append(
                dict(
                    origin=name,
                    frame=j,
                    peak=round(max(ys), 4),
                    sim=round(float(x.max()), 4),
                    mae=round(float(np.abs(np.array(ys) - x).mean()), 5),
                    early_attack=int(any(9 <= f["key"] <= 11 for f in frames[j : j + 20])),
                    dx=round(frames[j + 41]["state"]["footX"] - src["footX"], 4),
                )
            )
    return out


def run(dest, proof=False, cross=False):
    start = time.perf_counter()
    rows, bank = diagnostic(cross=cross)
    if proof:
        with np.load(OUT / "terrain.npz") as data:
            for k, v in bank.items():
                np.testing.assert_array_equal(v, data[k])
    else:
        np.savez_compressed(dest / "terrain.npz", **bank)
    csvout(dest / "terrain.csv", rows)
    csvout(dest / "takeoffs.csv", replay_observed())
    print(rows)
    print(
        "physics checks passed",
        len(bank["params"]),
        len(bank["actions"]),
        time.perf_counter() - start,
    )


if __name__ == "__main__":
    run(OUT, cross=True)
