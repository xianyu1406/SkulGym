"""Stand-alone model evaluation, grouped optimizer statistics and recorded movement edges."""

from common54 import *
from heldout54 import model
import torch


def diagnostic(dest):
    data = read(CFG / "independent.json")
    net = model().eval()
    net.load_state_dict(torch.load(OUT / "critic/critic.pt", map_location="cpu", weights_only=True))
    with np.load(dest / "branches.npz") as z:
        x = z["x"]
        scores = net(torch.tensor(x).float()).squeeze(-1).detach().numpy()
        r = z["results"]
    assert len(r) == len(data)
    out = []
    for j, (c, v) in enumerate(zip(data, scores, strict=True)):
        price = r[j, :, 7] / 7 + r[j, :, 3] / 900 + (r[j, :, 3] == 0) * 12
        for name, i in [
            ("model", int(v.argmin())),
            ("nearest", int(np.argmin([abs(a["x"]) for a in c["actors"][:3]]))),
            ("hindsight", int(price.argmin())),
        ]:
            out.append(
                dict(
                    condition=j,
                    group=c["group"],
                    policy=name,
                    slot=i,
                    predicted=round(float(v[i]), 5),
                    regret=round(float(price[i] - price.min()), 6),
                    success=int(r[j, i, 3] > 0),
                    unhurt=int(r[j, i, 3] > 0 and r[j, i, 7] == 0),
                    loss=int(r[j, i, 7]),
                )
            )
    csvout(dest / "critic-eval.csv", out)
    print(
        "branch regret",
        [
            (k, round(np.mean([r["regret"] for r in g]), 4), sum(v["unhurt"] for v in g))
            for k, g in group(out, "policy")
        ],
    )
    summary = []
    for method in ("random", "cma"):
        selected = [x for x in read(CFG / "selected.json")["per_seed"] if x["method"] == method]
        for splits in ("validation", "test"):
            pool = (
                selected
                if splits == "validation"
                else [
                    r
                    for r in csvread(dest / "policies.csv")
                    if r["policy"].startswith(method + "-")
                ]
            )
            for field in ("win", "clean", "loss", "frames", "worst", "p95", "switches"):
                values = [float(q[field]) for q in pool]
                summary.append(
                    dict(
                        method=method,
                        split=splits,
                        metric=field,
                        values=values,
                        mean=round(float(np.mean(values)), 5),
                        sample_sd=round(float(np.std(values, ddof=1)), 5),
                    )
                )
    csvout(dest / "variation.csv", summary)


def edges(out):
    res = []
    for phase in ("B", "C", "D", "E", "X", "H", "R"):
        for t in refphase(phase):
            with gzip.open(OUT / phase / t["file"]) as f:
                trigger = [
                    json.loads(line)
                    for line in f
                    if line.startswith(b'{"kind":"decision"') and b'"code":96,' in line
                ]
            if not trigger:
                continue
            ff = [q for q in stream(OUT / phase / t["file"]) if q["kind"] == "frame"]
            for d in trigger:
                k = d["t"]
                if k >= len(ff):
                    continue
                span = ff[k : k + 4]
                before = ff[max(k - 1, 0)]["state"]
                res.append(
                    dict(
                        phase=phase,
                        id=t["id"],
                        name=t["name"],
                        arm=t["arm"],
                        status=t["status"],
                        tick=k,
                        keys=[q["key"] for q in span],
                        masks=[q["state"]["held"] for q in span],
                        actual_dash=sum(q["dash"] for q in span),
                        start=before["footY"],
                        min_after=min(v["state"]["footY"] for v in ff[k : k + 24]),
                        landed=next(
                            (
                                i
                                for i, v in enumerate(ff[k : k + 90], 1)
                                if v["state"]["grounded"]
                                and v["state"]["footY"] < before["footY"] - 0.6
                            ),
                            None,
                        ),
                    )
                )
    csvout(out / "drop-audit.csv", res)
    return res


if __name__ == "__main__":
    diagnostic(OUT / "simulation")
    edges(OUT / "results")
