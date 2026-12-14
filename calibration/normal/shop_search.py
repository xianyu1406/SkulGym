"""GPU search for shop preferences; counterfactual *cashflow* model, not a game result.
Resample distributions after splitting original seed groups. No control sees prices,
future offers, incoming damage or seed. The Monte Carlo proxy is deliberately varied
for healing, counterattack, damage, armor and cash value. No item HP is set in game.
"""

from basech import *
from valuation import SETS, BASE_VALUES
from itertools import product
import torch
from time import perf_counter

COLUMNS = ("pair_hp", "first_hp", "heal_below", "reserve", "min_value")


def grid():
    rows = list(
        product(
            (0.41, 0.51, 0.63, 0.75),
            (0.62, 0.74, 0.86, 0.98),
            (0.75, 0.84, 0.91, 0.98),
            (0, 630, 850),
            (2, 8, 14),
        )
    )
    return [(1.1, 1.1, 0.91, 0, 2), (0.50, 0.71, 0.91, 840, 2)] + [a for a in rows if a[1] >= a[0]]


def prepare(data, hold, raw):
    unique = {}
    for b in data["boards"]:
        if (b["fold"] == 0) != hold or b["roll"] or b["sequence"] > 2:
            continue
        unique.setdefault((b["seed"], b["sequence"], tuple(b["stock"])), b)
    # Prices estimated from fit receipts only. Coupon, inventory reroll and
    # ability choices are intentionally outside this small optimization.
    fit = [q for q in data["prices"] if q["fold"] != 0 and q["paid"] > 0]
    costs = {}
    for seq in (1, 2):
        for kind in ("food", "item"):
            costs[seq, kind] = [
                k["paid"] for k in fit if k["sequence"] == seq and k["kind"] == kind
            ]
            assert costs[seq, kind]
    exposures = [
        e
        for e in data["encounters"]
        if e["fold"] != 0 and e["revenge"] < 2 and not e["armor"] and e["chapter"] == "Chapter1"
    ]
    groups = sorted({str(b["seed"]) for b in unique.values()})

    def feature(z):
        rev = SETS["revenge"][0]
        return [
            int(z in rev),
            int(z == "BasicCarleonArmor"),
            float(BASE_VALUES.get(z, 3.0)),
            float(
                dict(DimLightDarkQuartz=25, ResentmentStone=30, GoldenIncenseBurner=35).get(z, 0)
            ),
        ]

    rows = []
    rng = random.Random(raw)
    for b in unique.values():
        seq = b["sequence"]
        rack = [[v for v in feature(q)] for q in b["stock"]]
        for j in range(80):
            # Exposure to 2..5 observed ordinary-room damage draws. No dead
            # starts or censored final rooms are re-labelled as cleared.
            sample = [rng.choice(exposures) for _ in range(rng.randint(2, 5))]
            loss = sum(p["loss"] for p in sample)
            drops = sum(min(10, p["healing"]) for p in sample)
            rev = sum(q in SETS["revenge"][0] for q in b["bag"])
            armor = int("BasicCarleonArmor" in b["bag"])
            price = [rng.choice(costs[seq, "item"]) for _ in range(4)]
            rows.append(
                [
                    float(b["hp"]),
                    b["cap"],
                    b["gold"],
                    rev,
                    armor,
                    len(b["bag"]),
                    rng.choice(costs[seq, "food"]),
                    rng.choice([30, 35, 40]),
                    loss,
                    drops,
                    rng.uniform(0.3, 0.7),
                    rng.uniform(0.12, 0.17),
                    rng.uniform(0.007, 0.021),
                    *price,
                    *[u for row in rack for u in row],
                ]
            )
    return torch.tensor(rows, dtype=torch.float32), dict(
        seeds=groups, boards=len(unique), counterfactuals=len(rows)
    )


def predict(batch, params):
    n = len(params)

    def group(i):
        return batch[:, i].unsqueeze(0).expand(n, -1)

    hp, cap, gold, rev, coat, slots, fee, eat, loss, drops, healcoef, armorcoef, cash = (
        group(i) for i in range(13)
    )
    pair, first, below, reserve, minimum = params[:, :, None].unbind(dim=1)
    item_cost = batch[None, :, 13:17]
    rack = batch[None, :, 17:].reshape(1, -1, 4, 4)
    addrev, addarmor, val, addcap = rack.unbind(dim=-1)
    able = val >= 0
    food_seen = hp < 0
    bonus = torch.zeros_like(gold)
    lookup = lambda x, idx: x.expand(n, -1, -1).gather(2, idx.unsqueeze(-1)).squeeze(-1)
    for _ in range(5):
        low = hp < below * cap
        has = rev >= 2
        opportunity = (~has).unsqueeze(-1) & (addrev > 0) & able
        prefer = (hp >= torch.where(rev == 1, pair, first) * cap) & ((rev == 1) | (gold < 1080.0))
        urgent = prefer & opportunity.any(dim=-1) & (slots < 9) & (hp > 0.5 * cap) & (gold >= 360)
        try_food = (~food_seen) & low & (~urgent) & (gold > 0)
        buyfood = try_food & (gold >= fee)
        g1 = gold - fee * buyfood
        hp1 = torch.minimum(cap, hp + eat * buyfood)
        legal = (~try_food) & (gold >= 360) & (slots < 9) & ((hp > 0.50 * cap) | food_seen)
        qval = val + opportunity.float() * (16 + 42 * (rev == 1).unsqueeze(-1))
        bar = torch.maximum(
            minimum,
            torch.where(
                slots < 3, 2.0, torch.where(slots < 5, 6.0, torch.where(slots < 7, 12.0, 18.0))
            ),
        )
        bar = torch.where(
            (rev == 1) & (gold < reserve), torch.maximum(bar, torch.full_like(bar, 16.0)), bar
        )
        mask = able & legal.unsqueeze(-1) & ((val >= bar.unsqueeze(-1)) | opportunity)
        mask &= (~urgent.unsqueeze(-1)) | opportunity
        score, index = torch.where(mask, qval, -1.0).max(dim=-1)
        try_item = score >= 0
        price = lookup(item_cost, index)
        bought = try_item & (price <= g1)
        gold = g1 - price * bought
        rev = rev + lookup(addrev, index) * bought
        cap = cap + lookup(addcap, index) * bought
        coat = coat + lookup(addarmor, index) * bought
        slots = slots + bought
        bonus = bonus + lookup(val, index).clamp(0, 25) * bought
        hp = hp1
        able = able & ~(
            (torch.arange(4, device=hp.device) == index.unsqueeze(-1)) & try_item.unsqueeze(-1)
        )
        food_seen = food_seen | try_food
    # This is utility under a simplified model. Protect the negative tail,
    # and do not use cash as a substitute for surviving.
    margin = hp - loss * (1 - armorcoef * (coat >= 1)) * (1 - healcoef * (rev >= 2)) + drops * 0.75
    welfare = (
        margin.clamp(-70, 145)
        + 25 * (margin > 0)
        + 0.22 * bonus
        + gold.clamp(0, 1750) * cash
        + 8 * (rev >= 1)
        + 10 * (rev >= 2)
        + 0.27 * (cap - 100)
    )
    return torch.stack(
        [
            welfare.mean(1),
            (margin > 0).float().mean(1),
            (rev >= 2).float().mean(1),
            margin.mean(1),
            gold.mean(1),
            hp.mean(1),
            ((margin <= 0) * margin).mean(1),
        ],
        dim=1,
    )


def fit(tag, source):
    run = LOG / "market" / tag
    run.mkdir(exist_ok=False, parents=True)
    inp = LOG / "market" / source / "data.json"
    assert sha(inp) == read(inp.parent / "record.json")["output"]
    data = read(inp)
    allp = grid()
    t0 = perf_counter()
    fit, desc = prepare(data, False, 377113)
    held, ds = prepare(data, True, 851043)
    assert not set(desc["seeds"]) & set(ds["seeds"])
    seal(
        run / "plan.json",
        dict(
            seed_fit=377113,
            seed_held=851043,
            dev=desc,
            hold=ds,
            grid=allp,
            code=sha(Path(__file__)),
            input=sha(inp),
            model="shop proxy, folds by old seed, fitted price resampling, no later rooms or real advantage implied",
        ),
    )
    assert torch.cuda.is_available()
    device = "cuda"
    torch.cuda.reset_peak_memory_stats()
    a = fit.to(device)
    pr = torch.tensor(allp, dtype=torch.float32, device=device)
    torch.set_num_threads(2)
    cpu = predict(fit[:80], pr[:5].cpu())
    gpu = predict(a[:80], pr[:5])
    torch.testing.assert_close(cpu, gpu.cpu(), rtol=0.00003, atol=0.0002)
    torch.cuda.synchronize()
    pre = perf_counter() - t0
    t = perf_counter()
    result = torch.cat([predict(a, x) for x in pr.split(80)])
    torch.cuda.synchronize()
    elapsed = perf_counter() - t
    top = int(result[:, 0].argmax())
    metrics = ["utility", "positive_margin", "two_revenge", "margin", "gold", "hp", "negative_tail"]
    rows = [
        dict(index=i, **dict(zip(COLUMNS, p)), **dict(zip(metrics, q)))
        for i, (p, q) in enumerate(zip(allp, result.cpu().tolist()))
    ]
    csvout(run / "fit.csv", rows)
    seal(
        run / "frozen.json",
        dict(
            index=top,
            params=dict(zip(COLUMNS, allp[top])),
            metrics=rows[top],
            hash=sha(run / "fit.csv"),
        ),
    )
    ids = list(dict.fromkeys([0, 1, top]))
    test = predict(held.to(device), pr[ids]).cpu().tolist()
    out = dict(
        surrogate=True,
        train_s=elapsed,
        prepare_s=pre,
        device=torch.cuda.get_device_name(),
        peak=torch.cuda.max_memory_allocated(),
        combinations=len(allp),
        samples=len(a) * len(allp),
        throughput=len(a) * len(allp) / elapsed,
        ids=ids,
        train=[rows[i] for i in ids],
        test=[dict(index=i, **dict(zip(metrics, v))) for i, v in zip(ids, test)],
    )
    seal(run / "summary.json", out)
    print(typed(out))


if __name__ == "__main__":
    fit(sys.argv[1], sys.argv[2])
