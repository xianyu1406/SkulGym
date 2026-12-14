"""Short-window exhaustive diagnostics and paired V5.1 replays on GPU or CPU."""

from common511 import OUT, V51, CFG, read, write, csvout, rows, csvread, sha
from control511 import CODES
from batch51 import (
    Batch,
    prepare,
    legal,
    join,
    gather,
    low_actor,
    high_actor,
    greedy,
    alternatives,
    Priority,
)
from skulgym.twin.core import L, Engine
from teacher51 import pack
import torch, numpy as np


def options(base, n, device):
    grid = torch.arange(base**4, device=device)
    return torch.stack([(grid // (base**i)) % base for i in range(4)]).repeat(1, n)


def init(device):
    return low_actor(device), high_actor(V51 / "model/active.pt", device)


def action(e, lo, hi, arm="active"):
    x = e.obs
    begin = e.time == 0
    flip = greedy(hi, x, e.age, begin)
    before = lo(x).argmax(1)
    other = lo(alternatives(x)).argmax(1)
    if arm == "hold_active":
        flip &= begin
    elif arm == "key_gate":
        flip &= begin | (before != other)
    elif arm == "category_gate":
        flip &= begin | (before // 3 != other // 3)
    elif arm == "near":
        flip = torch.zeros_like(begin)
    elif arm == "nearest_live":
        flip = x[:, 27] < x[:, 15]
    elif arm == "opening":
        flip &= begin
    elif arm != "active":
        raise KeyError(arm)
    actual = e.available() & flip
    return actual, torch.where(actual, other, before), before, other


def opening_bank(cases, device, seed, lead=0):
    shifted = [r | dict(keys=r["keys"][: len(r["keys"]) - lead]) for r in cases]
    return prepare(shifted, device, seed)


def run16(bank, radix, device, lo, hi, block=12):
    size = len(bank[0])
    count = radix**4
    output = []
    keys = []
    for start in range(0, size, block):
        n = min(size - start, block)
        idx = torch.arange(start, start + n, device=device).repeat_interleave(count)
        choices = options(radix, n, device)
        if radix == 2:
            env = Priority([], n * count, device=device, bank=bank, auto=False)
            env.reset(idx)
            commands = []
            for q in choices:
                env.choose(q > 0)
                a = lo(env.obs).argmax(1)
                env.step(a)
                commands.append(a)
            damage = env.harms
        else:
            e = Engine(n * count, device, repeat=4)
            e.load(bank, idx)
            lut = torch.tensor(CODES, device=device)
            commands = []
            for q in choices:
                e.tick(lut[q])
                commands.append(q)
            damage = 100 - e.s[:, L.HP]
        output.append(damage.view(n, count))
        keys.append(torch.stack(commands, 1).view(n, count, 4))
    return torch.cat(output), torch.cat(keys)


@torch.no_grad()
def replay_review(folder, device):
    lo, hi = init(device)
    cases = read(V51 / "pressure-programs.json")
    seeds = read(V51 / "pressure-lock.json")["sim_seeds"]
    original = join([opening_bank(cases, device, s) for s in seeds])
    ref = csvread(OUT / "review/opening-search.csv")
    summary = []
    for rad, kind in ((2, "priority"), (9, "controls"), (3, "walk")):
        damages, acts = run16(original, rad, device, lo, hi)
        for i, (d, a) in enumerate(zip(damages.cpu(), acts.cpu(), strict=True)):
            where = (d == 0).nonzero().flatten()

            def code(j, keys=a):
                return " ".join(str(CODES[k]) for k in keys[j].tolist())

            r = dict(
                case=cases[i % len(cases)]["name"],
                rep=i // len(cases) + 1,
                intervention=kind,
                sequences=rad**4,
                safe_16=len(where),
                min_loss=int(d.min()),
                max_loss=int(d.max()),
                first_sequence=code(0),
                example_safe=code(where[0]) if len(where) else "",
            )
            assert ref[len(summary)] == {k: str(v) for k, v in r.items()}
            summary.append(r)
    csvout(folder / "opening-replayed.csv", summary)
    modes = ["active", "hold_active", "key_gate", "near", "nearest_live", "category_gate"]
    comparison = []
    source = csvread(OUT / "review/gate-study.csv")
    for group in ("blind", "handover", "pressure"):
        cases = read(
            V51 / f"{group}-programs.json"
            if group != "blind"
            else V51.parents[0] / "configs/v5.1/blind.json"
        )
        seeds = read(V51 / ("freeze.json" if group == "blind" else group + "-lock.json"))[
            "sim_seeds"
        ]
        for lead in (0, 4, 8, 12, 16) if group == "pressure" else (0,):
            base = join([opening_bank(cases, device, s, lead) for s in seeds])
            valid = legal(base).nonzero().flatten()
            b = gather(base, valid)
            n = len(valid)
            ix = torch.arange(n * len(modes), device=device)
            e = Priority([], len(ix), device=device, bank=b, auto=False, horizon=720 + lead)
            e.reset(ix % n)
            mode = ix // n
            total = torch.zeros(len(ix), 8, dtype=torch.long, device=device)
            for j in range((720 + lead) // 4):
                start = e.time == 0
                a = lo(e.obs).argmax(1)
                o = lo(alternatives(e.obs)).argmax(1)
                pick = greedy(hi, e.obs, e.age, start)
                pick &= ~((mode == 1) & ~start)
                pick &= ~((mode == 2) & ~start & (a == o))
                pick &= mode != 3
                pick = torch.where(mode == 4, e.obs[:, 27] < e.obs[:, 15], pick)
                pick &= ~((mode == 5) & ~start & (a // 3 == o // 3))
                sw = e.choose(pick)
                _, _, _, _, m = e.step(lo(e.obs).argmax(1))
                total += torch.stack(
                    [
                        m["killed"],
                        m["clean"],
                        m["loss"],
                        m["elapsed"],
                        m["miss"],
                        sw,
                        sw & (a == o),
                        (m["log"][:, :, 6] == 7).sum(1),
                    ],
                    1,
                )
                if j % 20 == 19 and e.done.all():
                    break
            for i, t in enumerate(total.cpu().tolist()):
                row = int(valid[i % n])
                case = cases[row % len(cases)]["name"]
                rec = dict(
                    group=group,
                    lead=lead,
                    mode=modes[i // n],
                    case=case,
                    rep=row // len(cases) + 1,
                    **dict(
                        zip(
                            "double clean loss frames miss switches no_key_change dash".split(),
                            t,
                            strict=True,
                        )
                    ),
                )
                assert source[len(comparison)] == {k: str(v) for k, v in rec.items()}, rec
                comparison.append(rec)
    csvout(folder / "gate-replayed.csv", comparison)
    print("Exact review reproduction", len(summary), len(comparison), flush=True)


@torch.no_grad()
def classify(folder, device):
    q = read(CFG / "train.json")
    seeds = [81321, 165335, 194718]
    lo, hi = init(device)
    bank = join([prepare(q, device, z) for z in seeds])
    x = bank[0]
    e = Priority([], len(x), device=device, bank=bank, auto=False)
    e.reset(torch.arange(len(x), device=device))
    first = []
    keys = []
    both = []
    for j in range(4):
        vote, a, b, o = action(e, lo, hi)
        keys.append(a)
        both.append(b != o)
        e.choose(vote)
        e.step(a)
        first.append(e.harms.clone())
    failed = ((e.harms > 0) & legal(bank)).nonzero().flatten()
    bad = gather(bank, failed)
    h, ha = run16(bad, 2, device, lo, hi)
    y, ya = run16(bad, 9, device, lo, hi)
    move, ma = run16(bad, 3, device, lo, hi)
    joint = torch.stack(keys, 1)[failed].cpu()
    diff = torch.stack(both, 1)[failed].cpu()
    summary = []
    ids = []
    pre = join([opening_bank(q, device, z, 8) for z in seeds])
    moved = gather(pre, failed)
    early = Priority([], len(failed), device=device, bank=moved, auto=False)
    early.reset(torch.arange(len(failed), device=device))
    for _ in range(6):
        vote, a, _, _ = action(early, lo, hi)
        early.choose(vote)
        early.step(a)
    for i, k in enumerate(failed.tolist()):
        ns = int((h[i] == 0).sum())
        nc = int((y[i] == 0).sum())
        nm = int((move[i] == 0).sum())
        case = q[k % len(q)]
        group = "priority" if ns else "controls" if nc else "late"
        assert ns == 0 or nc > 0
        example = int((h[i] if ns else y[i]).argmin())
        best = (ha[i] if ns else ya[i])[example]
        summary.append(
            dict(
                index=k,
                case=case["name"],
                group=case["group"],
                rep=k // len(q) + 1,
                kind=group,
                priority_safe=ns,
                control_safe=nc,
                walk_safe=nm,
                actual=[CODES[v] for v in joint[i].tolist()],
                changed_options=diff[i].tolist(),
                harm=int(e.harms[k]),
                cd=int(x[k, L.DCD]),
                best=[CODES[a] for a in best.tolist()] if nc else [],
                early_valid=bool(legal(moved)[i]),
                early24_loss=int(early.harms[i]),
            )
        )
    csvout(folder / "failure-classes.csv", summary)
    stats = {g: sum(r["kind"] == g for r in summary) for g in ("priority", "controls", "late")}
    stats.update(
        n=len(x),
        legal=int(legal(bank).sum()),
        fail=len(summary),
        seeds=seeds,
        moved_unhurt=sum(
            r["kind"] == "late" and r["early_valid"] and not r["early24_loss"] for r in summary
        ),
    )
    write(folder / "class-stats.json", stats)
    print(stats)
    return summary


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        replay_review(OUT / "results", "cuda")
        classify(OUT / "results", "cuda")
