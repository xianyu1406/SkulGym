"""Post-freeze, offline-only local intervention. Never used in an online action."""

from common52 import *
import torch
import numpy as np
from skulgym.mob import Engine, CODES, take
from skulgym.mob.env import Mob, encode
from skulgym.mob.network import baseline
from skulgym import layout as L
from simulate52 import anchor, physical, first
from teacher52 import index_state, concat


def context(bank, assigned, tapes, device):
    # Fixed inputs to an observed boundary. The controller is allowed neither
    # the start time nor the recorded future. Leave unmatched causes unresolved.
    samples = []
    groups = {}
    for i, (t, r) in enumerate(zip(assigned, tapes)):
        if not r or t["status"] != "damaged":
            continue
        tick = first(q["loss"] for q in r["frames"])
        start = max(0, ((tick - 1) // 4 - 3) * 4)
        groups.setdefault(start, []).append(i)
    if not groups:
        return None, []
    st = []
    for start, indices in sorted(groups.items()):
        n = len(indices)
        q = [tapes[i] for i in indices]
        ts = [assigned[i] for i in indices]
        ids = torch.tensor(indices, device=device)
        b = take(bank, ids)
        e = Mob(n=n, bank=b, device=device, auto=False, horizon=736)
        e._reset(torch.arange(n, device=device))
        for j in range(start // 4):
            e.engine.slots.copy_(
                torch.tensor([r["decisions"][j]["slot"] for r in q], device=device)
            )
            e.advance(
                torch.tensor([CODES.index(r["decisions"][j]["code"]) for r in q], device=device)
            )
        before = [r["frames"][start - 1] if start else r["initial"] for r in q]
        valid = (~e.done) & (e.engine.s[:, L.HP] == 100)
        # Local reconstruction cannot reinstate a killed actor in the real
        # game. Use observed remaining lives only in this speculative branch.
        s, w, slots = anchor(e.engine.save(), [dict(initial=a) for a in before], ts, device)
        for k in range(8):
            v = w[:, 8 + 16 * k : 24 + 16 * k]
            observed = torch.tensor(
                [k < len(a["actors"]) and bool(a["actors"][k]) for a in before], device=device
            )
            v[:, 9].masked_fill_(~observed, 0)
        slots.copy_(torch.tensor([r["decisions"][start // 4]["slot"] for r in q], device=device))
        e.engine.load((s, w, slots))
        # Preserve history indexed by physical spawn identities.
        for h, r in enumerate(q):
            if start:
                past = r["frames"][start - 5] if start > 4 else r["initial"]
                old = r["decisions"][start // 4 - 1]["obs"]
                feat = np.array(old[80:], dtype=np.float32).reshape(-1, 28)
                e.prev[h] = torch.tensor(old[:12], device=device)
                e.old[h, : len(feat)] = torch.as_tensor(feat[:, :12], device=device)
        st.append(e.save_state())
        for idx, r, usable in zip(indices, q, valid.tolist()):
            hit = first(f["loss"] for f in r["frames"])
            sources = r["frames"][hit - 1]["contacts"]
            source = [k for k, _, loss, *_ in sources if loss]
            samples.append(
                dict(
                    id=idx,
                    name=assigned[idx]["name"],
                    arm=assigned[idx]["arm"],
                    first=hit,
                    start=start,
                    source=source,
                    usable=usable,
                    order=[d["slot"] for d in r["decisions"][start // 4 : start // 4 + 4]],
                    sequence=[d["code"] for d in r["decisions"][start // 4 : start // 4 + 4]],
                )
            )
    return concat(st), samples


@torch.no_grad()
def explore(state, rows, device):
    if not rows:
        return
    actor = baseline(device)
    codes = torch.tensor(CODES, device=device)
    for begin in range(0, len(rows), 8):
        pack = rows[begin : begin + 8]
        size = len(pack)
        ix = torch.arange(begin, begin + size, device=device)
        source = take(state["arena"], ix)
        same = Engine(size, device, repeat=4, capacity=8)
        same.load(source)
        cmds = torch.tensor([(r["sequence"] + [0] * 4)[:4] for r in pack], device=device)
        trace = torch.cat([same.tick(k).clone() for k in cmds.T], 1).cpu().numpy()
        for trial, log in zip(pack, trace):
            hit = first(q[25::12].sum() for q in log)
            source_idx = np.flatnonzero(log[hit - 1, 25::12]).tolist() if hit else []
            trial.update(
                replay_tick=trial["start"] + hit if hit else None,
                replay_source=source_idx,
                matched=bool(
                    trial["usable"]
                    and hit
                    and abs(hit + trial["start"] - trial["first"]) <= 2
                    and set(source_idx) & set(trial["source"])
                ),
            )
        for base, name in ((3, "targets"), (9, "actions")):
            branches = base**4
            index = ix.repeat_interleave(branches)
            grid = torch.arange(branches, device=device).repeat(size)
            moves = torch.stack([(grid // base**j) % base for j in range(4)])
            if base == 3:
                sim = Mob(n=len(index), bank=source, device=device, auto=False, horizon=736)
                sim.load_state(index_state(state, index))
                actual = []
                for j in range(4):
                    dest = moves[j]
                    a = sim.engine.entities
                    allowed = a[:, :, 9].gather(1, dest[:, None])[:, 0] > 0
                    sim.engine.slots.copy_(
                        torch.where(allowed & ~sim.done, dest, sim.engine.slots.long())
                    )
                    x = sim.observe()
                    keys = actor(x[:, :80]).argmax(1)
                    actual.append(keys)
                    sim.advance(keys)
                damage = 100 - sim.engine.s[:, L.HP]
                sequence = torch.stack(actual)
            else:
                engine = Engine(len(index), device, repeat=4, capacity=8)
                engine.load(state["arena"], index)
                for move in moves:
                    engine.tick(codes[move])
                damage = 100 - engine.s[:, L.HP]
                sequence = moves
            for j, (trial, dmg) in enumerate(zip(pack, damage.view(size, branches).cpu())):
                k = j * branches + int(dmg.argmin())
                trial[name + "_safe"] = int((dmg == 0).sum())
                trial[name + "_min"] = int(dmg.min())
                trial[name + "_keys"] = (
                    [CODES[a] for a in sequence[:, k].tolist()] if not dmg.min() else []
                )
                if base == 3:
                    trial["selected"] = moves[:, k].tolist() if not dmg.min() else []
                    observed = sum(v * 3**i for i, v in enumerate(trial["order"]))
                    trial["same_order_loss"] = int(dmg[observed])
    for row in rows:
        if row["targets_safe"]:
            assert row["actions_safe"]
        row["classification"] = (
            "external"
            if any(k < 0 or k >= 3 for k in row["source"])
            else "unmatched"
            if not row["matched"]
            else "same_order_safe"
            if not row["same_order_loss"]
            else "alternative_priority_path"
            if row["targets_safe"]
            else "requires_different_inputs"
            if row["actions_safe"]
            else "no_safe_sequence"
        )


def windows(phase, plan, tapes, device):
    state, rows = context(physical(plan, device), plan, tapes, device)
    explore(state, rows, device)
    return [dict(phase=phase, **x) for x in rows]
