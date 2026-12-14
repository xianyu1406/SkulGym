"""Recognize sparse alternating one-way decks with a long diagonal gap.
Score the available feedback laws in parallel on the measured local model.
No future actor state, map identifier, or predefined sequence.
"""

from basech import ROOT, read
import numpy as np
from terrain import Deck, Link, sign, axis, side
from passage import intersects
from flight import CHOICES
from functools import lru_cache

CURVE = np.asarray(read(ROOT / "configs/v2/motion.json")["dash_curve"]) * 1.0e-6
TABLE = np.asarray(CHOICES)


def candidate(s, t, o, g, known):
    p = g.current
    x = s["footX"]
    y = s["footY"]
    if not p or p.kind != 2 or p.span() > 5.2 or not 4.67 < o["dy"] < 17:
        return
    if not s["dashReady"] or s["rays"][4] < 4.74:
        return
    options = []
    for mid in g.nodes:
        if mid.kind != 2 or mid.span() < 1.12 or not 1.0 < mid.y - y <= 4.17:
            continue
        gap = max(mid.left - p.right, p.left - mid.right, 0)
        if not 4.16 < gap <= 8.4:
            continue
        if intersects(g, p, mid):
            continue
        k = sign(mid.center() - x)
        dep = p.edge(k) - k * 0.31
        target = mid.secure(dep, 0.81)
        projected = target - dep
        if abs(projected) > 9.25:
            continue
        if g.headroom(dep, y) < mid.y - y + 1.07 or any(
            g.headroom(dep + projected * v, y) < mid.y - y + 0.82 for v in (0.20, 0.42, 0.65, 0.86)
        ):
            continue
        higher = [
            z
            for z in g.nodes
            if z.kind in (1, 2)
            and 0.75 < z.y - mid.y < 4.34
            and z.y <= o["y"] + 0.58
            and z.dx(target) < 3.95
        ]
        if not higher:
            continue
        # A chain of rising steps beats a dash when it actually connects.
        if any(
            z in known
            and len(known[z][2]) <= 3
            and all(
                e.mode == "rise" and g.ban.get(e.key(), 0) <= t and g.edge_errors[e.key()] == 0
                for e in known[z][2]
            )
            for z in higher
        ):
            continue
        if any(
            z.kind == 1 and min(x, target) < z.center() < max(x, target) and z.y > y + 0.64
            for z in g.nodes
        ):
            continue
        risk = g.price(target, mid.y, t)
        if risk > 1.97:
            continue
        price = (
            abs(projected) * 10 + abs(x - dep) * 11 + min(z.dx(o["x"]) for z in higher) + risk * 22
        )
        edge = Link(p, mid, "rise", dep, target, price, risk, 0.44)
        if g.ban.get(edge.key(), 0) > t or g.edge_errors[edge.key()] >= 3:
            continue
        options.append(edge)
    if options:
        return min(options, key=lambda q: q.cost)


@lru_cache(maxsize=256)
def trial(gap, height, width, clearance, charges):
    # Sample launch uncertainty in the measured 60 Hz equations. All
    # candidates and offsets advance as one batch. This is a landing estimate.
    v0, dv, nmax, dtime = TABLE.T[:, None, :]
    dx0 = np.array([-0.13, -0.045, 0, 0.045, 0.13])[:, None]
    shape = (len(dx0), len(CHOICES))
    x = np.zeros(shape) + dx0
    y = np.zeros(shape)
    v = np.full(shape, np.sqrt(200.0))
    airborne = np.zeros(shape, bool)
    ended = airborne.copy()
    touch = np.zeros(shape, bool)
    age = np.full(shape, 80)
    uses = np.zeros(shape)
    aim = gap + min(1.08, width * 0.5)
    score = np.full(shape, -1.0)
    for u in range(120):
        if u % 4 == 0:
            delta = aim - x
            steer = np.where(abs(delta) > 0.148, np.sign(delta), 0.0)
            if u:
                # Match Transfer.steer aborts before calling a late boost.
                ended |= ((v < -2) & (height - y > 1.05)) | (height - y > 4.72)
                jump = (~airborne) & (v <= v0) & (clearance - y > 0.15) & (age >= 24)
                dash = (
                    (~jump)
                    & (uses < np.minimum(charges, nmax))
                    & (v <= dv)
                    & (y > height + 0.07)
                    & (delta > 1.84)
                    & (airborne | (v0 < -80))
                    & (((uses == 0) & (age >= 24)) | ((uses == 1) & (age >= dtime) & (age < 24)))
                )
                v = np.where(jump, np.sqrt(200.0), v)
                airborne |= jump
                age = np.where(dash, 0, age)
                uses += dash
        active = age < 24
        v = np.where(active, 0.0, np.maximum(-25.0, v - 40 / 60.0))
        x += np.where(active, CURVE[np.minimum(age, 23)], steer / 12)
        last = y.copy()
        y += v / 60
        v = np.where(y > clearance, 0.0, v)
        y = np.minimum(y, clearance)
        land = (~ended) & (v < 0) & (y <= height) & (last >= height - 0.008)
        cushion = np.minimum(x - gap, gap + width - x)
        ok = land & (cushion > 0.11)
        score = np.where(
            ok, 1 + np.minimum(cushion, 0.82) * 0.21 - 0.0007 * u - 0.029 * uses, score
        )
        touch |= ok
        ended |= land | ((v < 0) & (y < -0.45))
        age += 1
    return np.stack([touch.mean(0), score.mean(0)], axis=-1)


def rerank(s, t, e, transfer):
    call = transfer.call
    if not call or call["t"] != t or e.src.kind != 2 or e.dst.kind != 2:
        return
    gap = e.dst.dx(s["footX"])
    height = e.dst.y - s["footY"]
    if gap < 4.5 or height < 0.92:
        return
    charges = (1 if t - transfer.last < 25 else 2) if s["dashReady"] else 0
    if not charges:
        return
    cost = trial(
        round(gap, 2),
        round(height, 2),
        round(e.dst.span(), 2),
        min(8.0, round(s["rays"][4] - 0.5 * s["bodyHeight"], 2)),
        charges,
    )
    column = cost[:, 1].copy()
    before = call["choice"]
    column[before] += 0.031
    j = int(column.argmax())
    if cost[j, 0] < 0.6:
        return
    call.update(
        prior=int(before),
        choice=j,
        learned=(call["learned"] and before == j),
        landing=float(cost[j, 0]),
        search=True,
    )
