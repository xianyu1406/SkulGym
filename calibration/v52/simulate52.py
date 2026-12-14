"""Three independent comparisons: nominal closed loop, same keys, and observation-initialized same keys."""

from common52 import *
from scene52 import scene
from eval52 import *
from skulgym.mob import Engine, CODES
from skulgym import layout as L
from audit52 import measure
import torch, numpy as np


def physical(plan, device, mode="fit", backend="warp"):
    return prepare_rooms(
        [scene(t, 5200 + t["rep"], "fit" if mode == "legacy_face" else mode) for t in plan],
        device,
        backend,
        mode != "legacy_face",
    )


def prepare_rooms(cases, device, backend="warp", fix_face=True):
    # Assemble with no elapsed time. The general constructor uses a conservative
    # 300-unit margin. The left foot of map 24 permits 294 (player half is 268).
    # Install exact measured bounds before the first physical tick.
    init = [
        q | dict(keys=[], bounds=[max(300 - q["origin"], q["bounds"][0]), q["bounds"][1]])
        for q in cases
    ]
    arena = prepare(init, device, backend, 8)
    e = Engine(len(cases), device, backend, repeat=1, capacity=8)
    e.load(arena)
    # Probe 0,1,3,4,6 and 7 start facing right. The underlying V3 reset
    # derives facing from an unused dummy BX < ORIGIN. Set the visible spawn
    # orientation once, before any keys. Preserve the old adapter for audit.
    if fix_face:
        e.s[:, L.FACE] = 1
        e.s[:, L.INTENT] = 1
    limits = [c["origin"] + c["bounds"][0] for c in cases]
    assert min(limits) >= e.c.player_half
    e.w[:, 3] = torch.tensor(limits, device=device)
    size = max(len(q["keys"]) for q in cases)
    steps = torch.tensor([len(q["keys"]) for q in cases], device=device)
    commands = torch.tensor(
        [c["keys"] + [0] * (size - len(c["keys"])) for c in cases], device=device, dtype=torch.long
    )
    for j in range(size):
        log = e.tick(commands[:, j], (steps > j).int())
        if fix_face:
            # Probe 009 shows the first directional dash retains its start
            # facing but arms the next turn. Commit after the action edge only.
            key = commands[:, j]
            new = (log[:, 0, 6] == 7) & ((key == 7) | (key == 8))
            e.s[:, L.INTENT] = torch.where(new, ((key == 8).int() * 2 - 1), e.s[:, L.INTENT])
    e.lock()
    return e.save()


def initial(bank, i, c):
    s, w, k = (q[i] for q in bank)
    a = w[8:].reshape(-1, 16)
    center = w[7]
    return dict(
        x=(s[L.X] - center) / 1000,
        hp=int(s[L.HP]),
        face=int(s[L.FACE]),
        mode=int(s[L.MODE]),
        cd=int(s[L.DCD]),
        actors=[
            dict(
                x=(m[8] - center) / 1000,
                hp=int(m[9]),
                face=int(m[4]),
                phase=int(m[2]),
                hit=m[3] > 0,
            )
            if m[9] > 0
            else None
            for m in a[:c]
        ],
    )


def decode(log, c, origin, first, second):
    events = log[17:].reshape(-1, 12)[:c]
    q = dict(
        code=int(log[1]),
        x=(log[2] - origin) / 1000,
        hp=int(log[4]),
        face=int(log[5]),
        swing=int(log[6]) if log[6] in (1, 2) else 0,
        dash=log[6] == 7,
        cast=log[7] > 0,
        safe=log[8] > 0,
        mode=int(log[9]),
        focus=int(log[11]),
        after=int(log[12]),
        other=int(second),
        cd=int(log[14]),
        actors=[
            dict(
                x=(e[0] - origin) / 1000,
                hp=int(e[1]),
                phase=int(e[2]),
                face=int(e[3]),
                hit=bool(e[4]),
            )
            if e[1] > 0
            else None
            for e in events
        ],
        casts=np.flatnonzero(events[:, 5]).tolist(),
        ext_cast=[],
        dealt=events[:, 4].tolist(),
        killed=np.flatnonzero(events[:, 11]).tolist(),
        loss=int(events[:, 8].sum()),
        hit=bool(events[:, 4].sum()),
        contacts=[
            (j, int(e[10]), int(e[8]), bool(e[7]), False, "Ent")
            for j, e in enumerate(events)
            if e[6]
        ],
    )
    return q


@torch.no_grad()
def closed(plan, device, bank, pre, net):
    actor = baseline(device)
    snapshots = tuple(q.cpu().numpy() for q in bank)
    results = {}
    for arm in sorted({t["arm"] for t in plan}):
        picks = [t["id"] for t in plan if t["arm"] == arm]
        subset = take(bank, torch.tensor(picks, device=device))
        env = Mob(
            n=len(picks),
            device=device,
            bank=subset,
            auto=False,
            horizon=max(t["limit"] for t in plan),
        )
        env.limits.copy_(torch.tensor([plan[i]["limit"] for i in picks], device=device))
        _, tape = evaluate(env, actor, arm, net, retain=True)
        actions, targets, support, logs = [torch.stack(z).cpu().numpy() for z in zip(*tape)]
        for j, i in enumerate(picks):
            t = plan[i]
            header = initial(snapshots, i, t["count"])
            valid = header["hp"] == 100 and all(header["actors"][:3])
            frames = []
            calls = []
            if valid:
                prior = int(snapshots[2][i])
                for d in range(len(actions)):
                    if logs[d, j, 0, 0] == 0:
                        break
                    slot, other = int(targets[d, j]), int(support[d, j])
                    calls.append(
                        dict(
                            t=d * 4,
                            slot=slot,
                            other=other,
                            active=bool(d and prior != slot),
                            code=CODES[actions[d, j]],
                        )
                    )
                    for line in logs[d, j]:
                        if line[0]:
                            row = decode(line, t["count"], snapshots[1][i, 7], slot, other)
                            prior = row["after"]
                            frames.append(row)
            results[i] = dict(
                initial=header,
                frames=frames,
                decisions=calls,
                prep=pre[i],
                world=dict(wave=None, remaining=None, exit=None, clear=None),
            )
    return results


def simulated(t, tape, phase):
    fs = tape["frames"]
    status = (
        "invalid"
        if not fs
        else "dead"
        if fs[-1]["hp"] == 0
        else "timeout"
        if fs[-1]["after"] != -1
        else "clean"
        if fs[-1]["hp"] == 100
        else "damaged"
    )
    return measure(
        phase, t | dict(status=status, prefix_loss=100 - tape["initial"]["hp"]), tape, "sim"
    )


def anchor(bank, tapes, plan, device):
    s, w, slots = tuple(x.clone() for x in bank)
    for k in range(8):
        # Observed, relative position, health, direction and attack progress only.
        values = []
        for i, t in enumerate(plan):
            a = tapes[i]
            q = a["initial"] if a else None
            o = q["actors"][k] if q and k < len(q["actors"]) else None
            values.append(
                (1, round((o["x"] - q["x"]) * 1000), int(o["hp"]), int(o["face"]), o["phase"])
                if o
                else (0, 0, 0, 0, 0)
            )
        active, dx, hp, face, age = torch.tensor(values, device=device, dtype=torch.int32).T
        mask = active.bool()
        e = w[:, 8 + 16 * k : 24 + 16 * k]
        e[:, 8] = torch.where(mask, s[:, L.X] + dx, e[:, 8])
        e[:, 9] = torch.where(mask, hp, e[:, 9])
        e[:, 4] = torch.where(mask, face, e[:, 4])
        e[:, 2] = torch.where(mask, age, e[:, 2])
        for col, base in ((0, 1), (1, 0), (3, 0)):
            e[:, col].masked_fill_(mask & (age > 0), base)
    return s, w, slots


@torch.no_grad()
def identical(bank, plan, tapes, device):
    lengths = [len(r["frames"]) if r else 0 for r in tapes]
    width = max(lengths)
    command = torch.tensor(
        [
            [f["code"] for f in r["frames"]] + [0] * (width - lengths[i]) if r else [0] * width
            for i, r in enumerate(tapes)
        ],
        device=device,
        dtype=torch.long,
    )
    e = Engine(len(plan), device, repeat=1, capacity=8)
    e.load(bank)
    n = torch.tensor(lengths, device=device)
    out = []
    for j in range(width):
        out.append(e.tick(command[:, j], (j < n).int()).clone())
    return torch.cat(out, 1).cpu().numpy()


def first(seq):
    return next((j for j, v in enumerate(seq, 1) if v), None)


def compare(phase, t, real, sim, base, fixed, sync, origin, old):
    rf = real["frames"]
    sf = sim["frames"]
    cond = dict(
        phase=phase,
        id=t["id"],
        name=t["name"],
        arm=t["arm"],
        seed=t["seed"],
        rep=t["rep"],
        lead=t["lead"],
    )

    def harm(x):
        return int(x[17 + 8 :: 12].sum())

    def wind(q):
        return [bool(a and 0 < a["phase"] <= 45) for a in q["actors"][:3]]

    events = []
    paired = list(zip(rf, sf))
    cmd = first(a["code"] != b["code"] for a, b in paired)
    entry = cond | dict(
        live_frames=len(rf),
        sim_frames=len(sf),
        first_key=cmd,
        first_slot=first(a["focus"] != b["focus"] for a, b in paired),
        first_wind=first(wind(a) != wind(b) for a, b in paired),
        live_hurt=first(a["loss"] for a in rf),
        sim_hurt=first(a["loss"] for a in sf),
        fixed_hurt=first(harm(f) for f in fixed[: len(rf)]),
        sync_hurt=first(harm(f) for f in sync[: len(rf)]),
        live_loss=sum(f["loss"] for f in rf),
        sim_loss=sum(f["loss"] for f in sf),
        fixed_loss=sum(harm(f) for f in fixed[: len(rf)]),
        sync_loss=sum(harm(f) for f in sync[: len(rf)]),
    )
    diag = []
    for label, data in [
        ("legacy_face", old),
        ("original", base),
        ("fit", fixed),
        ("observed", sync),
    ]:
        seq = [(x, y) for x, y in zip(rf, data) if y[0]]
        for limit in (16, 64):
            xx = []
            dx = []
            winddiff = face = hits = art = dr = realhits = 0
            for x, y in seq[:limit]:
                xx.append(abs(x["x"] - (y[2] - origin) / 1000))
                for k, a in enumerate(x["actors"][:3]):
                    v = y[17 + 12 * k : 29 + 12 * k]
                    if a and v[1] > 0:
                        dx.append(abs(a["x"] - x["x"] - (v[0] - y[2]) / 1000))
                        winddiff += int((0 < a["phase"] <= 45) != (0 < v[2] <= 45))
                        face += int(a["face"] != v[3])
                    hurts = any(z[0] == k and z[2] > 0 for z in x["contacts"])
                    hits += int(v[8] > 0 and hurts)
                    realhits += int(hurts)
                    art += int(v[8] > 0)
            diag.append(
                cond
                | dict(
                    condition=label,
                    limit=limit,
                    n=len(xx),
                    player_abs=round(float(sum(xx)), 6),
                    objects=len(dx),
                    dx_abs=round(float(sum(dx)), 6),
                    phase_error=winddiff,
                    direction_error=face,
                    matched=hits,
                    lost=realhits - hits,
                    extra=art - hits,
                )
            )
    for j, r in enumerate(rf):
        s = sf[j] if j < len(sf) else {}
        f = fixed[j]
        events.append(
            [
                phase,
                t["id"],
                j + 1,
                r["code"],
                s.get("code"),
                r["focus"],
                s.get("focus"),
                r["x"],
                s.get("x"),
                round(float((f[2] - origin) / 1000), 4) if f[0] else None,
                r["loss"],
                s.get("loss"),
                harm(f) if f[0] else None,
                harm(sync[j]) if sync[j, 0] else None,
                r["hp"],
                s.get("hp"),
                r["cd"],
                s.get("cd"),
                *[
                    w
                    for k in range(3)
                    for w in (
                        (r["actors"][k] or {}).get("x"),
                        (r["actors"][k] or {}).get("phase"),
                        (r["actors"][k] or {}).get("face"),
                        (r["actors"][k] or {}).get("hp"),
                        round(float((f[17 + k * 12] - origin) / 1000), 4) if f[0] else None,
                        int(f[19 + k * 12]) if f[0] else None,
                        int(f[20 + k * 12]) if f[0] else None,
                        int(f[18 + k * 12]) if f[0] else None,
                    )
                ],
            ]
        )
    return entry, diag, events


def report_phase(phase, plan, tapes, device):
    net = SetActor().to(device)
    net.load_state_dict(
        torch.load(OUT / "model/selected.pt", map_location=device, weights_only=True)
    )
    bank = physical(plan, device)
    base = physical(plan, device, "reference")
    old = physical(plan, device, "legacy_face")
    legacy = closed(plan, device, old, [[] for t in plan], net)
    old_trace = identical(old, plan, tapes, device)
    fits = closed(plan, device, bank, [[] for t in plan], net)
    reference = identical(base, plan, tapes, device)
    same = identical(bank, plan, tapes, device)
    obs = identical(anchor(bank, tapes, plan, device), plan, tapes, device)
    gaps = []
    diags = []
    frames = []
    scores = []
    for j, t in enumerate(plan):
        sim = fits[j]
        scores.append(simulated(t, sim, phase))
        if not tapes[j] or not tapes[j]["frames"] or t["status"] == "technical":
            continue
        a, b, c = compare(
            phase, t, tapes[j], sim, reference[j], same[j], obs[j], int(bank[1][j, 7]), old_trace[j]
        )
        gaps.append(a)
        diags.extend(b)
        frames.extend(c)
    return fits, scores, gaps, diags, frames, [simulated(t, legacy[t["id"]], phase) for t in plan]
