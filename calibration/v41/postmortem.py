"""After deployment only. Search simulator failures, never feed an edit into live play."""

from common41 import OUT, CFG, read, rows, csvout
from batch41 import prepare, paired, Runner, loadnet, utility, L
from online41 import CODES
from teacher import choices
from seal41 import verify
import torch


@torch.no_grad()
def interventions(folder, device):
    spec = verify()
    model = loadnet(OUT / "model/agent.pt", device)
    cases = read(CFG / "blind.json")
    banks = [
        paired(prepare(cases, device, seed=seed))
        for seed in read(CFG / "protocol.json")["sim_seeds"]
    ]
    bank = tuple(torch.cat(z) for z in zip(*banks, strict=True))
    order = [
        (c["name"], r + 1, b) for r in range(len(banks)) for c in cases for b in ("near", "far")
    ]
    failed = [
        q
        for q in rows(folder / "simulation.jsonl.gz")
        if q["policy"] == "agent" and not q["summary"]["clean"]
    ]
    a = choices(device)
    engine = Runner(bank, device, n=6562)
    out = []
    for q in failed:
        j = order.index((q["name"], q["rep"], q["binding"]))
        idx = torch.full((6562,), j, dtype=torch.long, device=device)
        orig = [v["code"] for v in q["decisions"][:4]]
        col = torch.tensor([CODES.index(v) for v in orig], device=device).reshape(-1, 1)
        labels = torch.cat([a, col], dim=1)
        r = engine.run(model, spec["extra"], idx=idx, forced=labels)
        t = r["totals"]
        assert t[-1, 2].item() == q["summary"]["loss"] and t[-1, 4].item() == q["summary"]["frames"]
        feasible = t[:, 0].bool()
        score = utility(t) + 1000 * (labels != col).sum(0)
        best = int(score.masked_fill(~feasible, 10**7).argmin())
        # A rejected dash would still change the held direction on release.
        # Keep a separate solution using only movement and attacks in the first 16 ticks.
        plain = feasible & (labels < 6).all(0)
        alt = int(score.masked_fill(~plain, 10**7).argmin())
        out.append(
            dict(
                id=q["id"],
                name=q["name"],
                binding=q["binding"],
                rep=q["rep"],
                cd=int(bank[0][j, L.DCD]),
                keys=orig,
                frames=int(t[-1, 4]),
                harm=int(t[-1, 2]),
                wins=int(feasible.sum()),
                total=6561,
                edit=[CODES[x] for x in labels[:, best].tolist()] if feasible.any() else None,
                edit_frames=int(t[best, 4]) if feasible.any() else None,
                edit_miss=int(t[best, 3]) if feasible.any() else None,
                plain_wins=int(plain.sum()),
                plain_total=6**4,
                plain_keys=[CODES[x] for x in labels[:, alt].tolist()] if plain.any() else None,
                plain_frames=int(t[alt, 4]) if plain.any() else None,
            )
        )
    if out:
        csvout(folder / "postmortem.csv", out)
    print("offline only", out)
    return out


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        interventions(OUT / "results", "cuda")
