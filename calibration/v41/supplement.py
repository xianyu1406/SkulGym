"""Additional paired burden test. The 3 cohorts have different provenance."""

from common41 import OUT, OLD, CFG, ROOT, read, rows, write, csvout, check_session, sha, keyhash
from seal41 import verify
from sim41 import paired, prepare, models, roll
from batch41 import subset, Runner, loadnet, utility, L
from online41 import CODES
from teacher import choices
from audit41 import verify_one
from tables41 import describe, stats
from visual41 import replay
from extra_split import additions
import numpy as np
import torch


def banks(device):
    spec = read(OUT / "extra-lock.json")
    groups = {"new": spec["initial"], "opened": read(CFG / "blind.json")}
    seeds = {"new": [410051, 410052], "opened": read(CFG / "protocol.json")["sim_seeds"]}
    result = {}
    for g, cases in groups.items():
        packs = [paired(prepare(cases, device, seed=s)) for s in seeds[g]]
        layout = [(q["name"], j + 1, b) for j in range(2) for q in cases for b in ("near", "far")]
        result[g] = (layout, tuple(torch.cat(z) for z in zip(*packs, strict=True)))
    v = sorted(
        [q for q in read(OLD / "order.json") if q["policy"] == "ppo"],
        key=lambda q: (q["rep"], q["name"]),
    )
    bank = prepare(
        [q["start"] for q in v], device, 8001, speeds=read(OLD / "results/speeds.json")["speeds"]
    )
    result["legacy"] = ([(q["name"], q["rep"], "near") for q in v], bank)
    return result


def counterpart():
    lock = read(OUT / "extra-lock.json")
    assert lock["runner"] == sha(ROOT / "calibration/v41/extra_live.py")
    assert sha(OUT / "train/safe-2179/actor.npz") == lock["extra"]
    assert sha(OUT / "train/safe-2179/agent.pt") == lock["torch"]
    with np.load(OUT / "train/safe-2179/actor.npz") as z:
        return {"agent": dict(z)}


def simulate_extra(spec, all_banks, device):
    data = []
    sim = {}
    for cohort, arm in (
        ("new", "champion"),
        ("new", "extra"),
        ("opened", "extra"),
        ("legacy", "extra"),
    ):
        tickets = [t for t in spec["order"] if t["cohort"] == cohort and t["arm"] == arm]
        layout, bank = all_banks[cohort]
        idx = torch.tensor(
            [layout.index((q["name"], q["rep"], q["binding"])) for q in tickets], device=device
        )
        selected = subset(bank, idx)
        predictions = roll(
            selected,
            "agent",
            counterpart() if arm == "extra" else models(),
            arm == "extra",
            device=device,
        )
        for t, r in zip(tickets, predictions, strict=True):
            entry = t | r
            sim[t["id"]] = entry
            data.append(describe(entry, entry, "sim") | dict(cohort=cohort, arm=arm))
    return data, [sim[j] for j in range(len(sim))]


@torch.no_grad()
def branches(all_banks, device):
    layout, bank = all_banks["new"]
    n = 9**4
    a = choices(device)
    out = []
    for arm in ("champion", "extra"):
        path = OUT / ("model" if arm == "champion" else "train/safe-2179")
        net = loadnet(path / "agent.pt", device)
        batch = 4
        running = Runner(bank, device, n=batch * (n + 1))
        base = Runner(bank, device).run(net, arm == "extra")
        total = base["totals"]
        keys = base["keys"]
        for k in range(0, len(layout), batch):
            idx = torch.arange(k, k + batch, device=device).repeat_interleave(n + 1)
            y = torch.cat(
                [a[:, None, :].expand(-1, batch, -1), keys[:, k : k + batch, None]], 2
            ).view(4, -1)
            z = running.run(net, arm == "extra", idx=idx, forced=y)["totals"].view(batch, n + 1, 10)
            assert torch.equal(z[:, -1], total[k : k + batch])
            e = running.e.engine
            e.load(bank, idx)
            mapping = torch.tensor(CODES, device=device)
            for step in y:
                e.tick(mapping[step])
            safe = (e.s[:, L.HP] == 100).view(batch, n + 1)[:, :-1]
            for i in range(batch):
                name, rep, binding = layout[k + i]
                success = z[i, :n, 0] > 0
                no_dash = (a < 6).all(0) & success
                pick = no_dash if no_dash.any() else success
                best = int(utility(z[i, :n]).masked_fill(~pick, 10**7).argmin())
                out.append(
                    dict(
                        arm=arm,
                        name=name,
                        rep=rep,
                        binding=binding,
                        cd=int(bank[0][k + i, L.DCD]),
                        valid16=int(safe[i].sum()),
                        wins=int(success.sum()),
                        wins_no_dash=int(no_dash.sum()),
                        unmodified=int(total[k + i, 0]),
                        original_loss=int(total[k + i, 2]),
                        original=[CODES[j] for j in keys[:, k + i].tolist()],
                        edit=[CODES[j] for j in a[:, best].tolist()] if pick.any() else [],
                        edit_frames=int(z[i, best, 4]) if pick.any() else None,
                    )
                )
    return out


def verify_extra(folder, device):
    freeze = verify()
    lock = read(OUT / "extra-lock.json")
    assert additions() == lock["initial"]
    real = check_session("extra-live")
    assert lock["locked"] < real["started"]
    assert real["actor"] == real["actor_after"] == freeze["actor"]
    assert real["extra"] == real["extra_after"] == lock["extra"]
    assert real["plan_sha"] == sha(OUT / "extra-lock.json") and real["freeze"] == sha(
        OUT / "freeze.json"
    )
    cases = {
        c["name"]: c
        for c in read(CFG / "blind.json")
        + lock["initial"]
        + [q["start"] for q in read(OLD / "order.json")]
    }
    extra = counterpart()
    primary = models()
    bank = banks(device)
    data, sim = simulate_extra(lock, bank, device)
    raw = {}
    for q, t in zip(lock["order"], real["trials"], strict=True):
        assert all(t[k] == v for k, v in q.items())
        case = cases[t["name"]]
        use = t["arm"] == "extra"
        r, _ = verify_one(
            t, case | dict(hash=keyhash(case["keys"])), extra if use else primary, use, "extra-live"
        )
        raw[t["id"]] = r
        data.append(
            describe(t, r, "live") | dict(cohort=t["cohort"], arm=t["arm"], sha256=t["sha256"])
        )
    headers = []
    for d in ("sim", "live"):
        for c, a in (
            ("new", "champion"),
            ("new", "extra"),
            ("opened", "extra"),
            ("legacy", "extra"),
        ):
            sub = [r for r in data if r["domain"] == d and r["arm"] == a and r["cohort"] == c]
            for b in ("all", "near", "far", *sorted({r["name"] for r in sub})):
                sel = [q for q in sub if b in ("all", q["binding"], q["name"])]
                if sel:
                    headers.append(dict(domain=d, cohort=c, arm=a, group=b, **stats(sel)))
    csvout(folder / "supplement.csv", data)
    csvout(folder / "supplement-groups.csv", headers)
    write(
        folder / "extra-session.json",
        {k: v for k, v in real.items() if k != "trials"} | dict(n=len(real["trials"])),
    )
    replay(folder, real["trials"], raw, sim, True)
    print(
        "Extra",
        [
            (r["domain"], r["cohort"], r["arm"], r["clean"], r["n"])
            for r in headers
            if r["group"] == "all"
        ],
    )


def advance_handover(folder, device):
    lock = read(OUT / "extra-lock.json")
    original = banks(device)["new"]
    table = []
    for lead in (16,):
        cases = [q | dict(keys=q["keys"][:-lead]) for q in lock["initial"]]
        prep = [paired(prepare(cases, device, seed=seed)) for seed in (410051, 410052)]
        state = tuple(torch.cat(a) for a in zip(*prep, strict=True))
        # Same original identity even after a change of order. Early start changes
        # only the handover; later decisions remain an online continuation.
        revised = (state[0], state[1], original[1][2])
        result = branches({"new": (original[0], revised)}, device)
        table.extend(dict(lead=lead, **row) for row in result)
    csvout(folder / "extra-earlier.csv", table)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        bank = banks("cuda")
        results = branches(bank, "cuda")
        csvout(OUT / "results/extra-branches.csv", results)
        print("unavoidable", sum(q["valid16"] == 0 for q in results if q["arm"] == "extra"))
