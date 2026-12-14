"""Secondary descriptive checks. Do not change assignments, decisions or primary outcomes."""

from common52 import *
from pilot52 import networks, logits, inference, CODES
from tables52 import groups
import numpy as np
from collections import Counter


def build(folder):
    nets = networks(OUT / "model/selected.npz")
    checks = []
    for r in lines(folder / "actions.jsonl.gz"):
        if r["phase"] != "exam":
            continue
        x = np.array(r["obs"], np.float32)
        a = x[80:].reshape(-1, 28)
        if not (a[:3, 0] > 0).all():
            continue
        if a[2, 27]:
            continue
        # C is present and outside the two slots. The compressed observations,
        # selected target, all other history and model weights stay unchanged.
        base = 0.4 * inference(nets["low"], x[:80])
        complete = int((base + logits(nets["set"], x)).argmax())
        assert complete == r["full_class"]
        if r["arm"] == "all":
            assert CODES[complete] == r["code"]
        warn = int(a[2, 6])
        cover = int(a[2, 10])
        hp = float(a[2, 1])
        a[2] = 0
        without = int((base + logits(nets["set"], x)).argmax())
        checks.append(
            dict(
                id=r["id"],
                arm=r["arm"],
                t=r["t"],
                slot=r["slot"],
                second=r["other"],
                wind=warn,
                line=cover,
                hp=round(41 * hp),
                full=CODES[complete],
                without_C=CODES[without],
                changed=int(complete != without),
            )
        )
    csvout(folder / "C-ablation.csv", checks)
    table = []
    for k, v in groups(checks, ["arm"]):
        changed = [q for q in v if q["changed"]]
        table.append(
            k
            | dict(
                n=len(v),
                episodes=len(set(x["id"] for x in v)),
                changed=len(changed),
                changed_episodes=len(set(x["id"] for x in changed)),
                critical=sum(x["wind"] * x["line"] for x in v),
                critical_changed=sum(x["wind"] * x["line"] for x in changed),
            )
        )
    csvout(folder / "C-summary.csv", table)
    episodes = csvread(folder / "episodes.csv")
    pairs = {}
    for q in episodes:
        if q["phase"] == "timing":
            pairs[q["domain"], q["name"], q["rep"], q["lead"]] = q
    timing = []
    for (domain, name, rep, lead), r in pairs.items():
        if lead == "0":
            continue
        base = pairs[domain, name, rep, "0"]
        timing.append(
            dict(
                domain=domain,
                name=name,
                rep=rep,
                lead=lead,
                unshifted=base["id"],
                earlier=r["id"],
                valid=int(r["valid"]) * int(base["valid"]),
                original_loss=base["loss"],
                earlier_loss=r["loss"],
                during_lead=r["early_loss"],
                delta_clean=int(r["clean"]) - int(base["clean"]),
                end_unshifted=base["aligned"],
                end_earlier=r["aligned"],
            )
        )
    csvout(folder / "lead-pairs.csv", timing)
    src = csvread(folder / "loss-events.csv")
    out = []
    for k, v in groups(src, ["phase", "domain", "enemy", "slot"]):
        out.append(
            k
            | dict(
                hits=len(v), loss=sum(float(z["hp"]) for z in v), episodes=len({z["id"] for z in v})
            )
        )
    csvout(folder / "sources.csv", out)
    # Epoch-neutral pairing, using only observed exposure after scoring.
    data = [r for r in episodes if r["phase"] == "exam" and r["valid"] == "1"]
    exposure = []
    for k, v in groups(data, ["domain", "arm"]):
        for metric in [
            "third_engaged",
            "third_contact",
            "all_wind",
            "all_cast",
            "three_wind",
            "strict",
            "all_contact",
            "four_plus",
            "external_hit",
            "first_other",
            "wind_after1",
            "wind_after2",
        ]:
            cohort = [q for q in v if float(q[metric]) > 0]
            exposure.append(
                k
                | dict(
                    condition=metric,
                    n=len(v),
                    exposed=len(cohort),
                    win=sum(int(q["win"]) for q in cohort),
                    clean=sum(int(q["clean"]) for q in cohort),
                    loss=sum(float(q["loss"]) for q in cohort),
                    post1=sum(float(q["post1"]) for q in cohort),
                )
            )
    csvout(folder / "exposure.csv", exposure)
    print("C-only verification", table)


if __name__ == "__main__":
    build(OUT / "results")
