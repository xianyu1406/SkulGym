"""Batched short-horizon sensitivity analysis. No synthetic success or imitation targets."""

from common56 import *
import torch, time


def branches(data, dev="cuda", width=64):
    if not data:
        raise ValueError("no validated local passive falls")
    # Float64 trajectory math, one batch for every snapshot x perturbation x alternative.
    z = lambda f: torch.tensor([float(q[f]) for q in data], dtype=torch.float64, device=dev)[
        :, None, None, None
    ]
    rng = np.random.default_rng(561144)
    perturb = rng.uniform(-1.0, 1.0, size=(len(data), width, 1, 1, 4))
    perturb[:, 0] = 0
    jitter = torch.tensor(perturb, dtype=torch.float64, device=dev)
    t = torch.arange(1, 21, dtype=torch.float64, device=dev)[None, None, None, :]
    prior = torch.tensor(
        [
            [0 if k == 0 else 1 if k == 2 else -1 for k in json.loads(q["keys"])]
            + [0] * (20 - int(q["lead"]))
            for q in data
        ],
        device=dev,
        dtype=torch.float64,
    )[:, None, None, :]
    codes = torch.cat(
        [
            prior,
            prior * 0,
            prior * 0 - 1,
            prior * 0 + 1,
            torch.where(t <= 8, prior * 0 - 1, prior * 0 + 1),
            torch.where(t <= 8, prior * 0 + 1, prior * 0 - 1),
        ],
        2,
    )
    x = codes.cumsum(3) / 12
    y = (z("vy") - 40 * t / 60 + jitter[..., 0] * 0.05).clamp_min(-25.0).cumsum(3) / 60
    key = t == z("lead")
    # Everything outside the observed support/clearance is explicitly unknown.
    enemy = z("dx") + z("vx") * t / 60 + jitter[..., 1] * 0.12
    close = (z("has_foe") > 0) & ((enemy - x).abs() < 1.7) & ((z("dy") - y).abs() < 1.35)
    valid = (
        (x >= z("lo") - 0.25)
        & (x <= z("hi") + 0.25)
        & (x < z("right") - 0.27)
        & (x > -z("left") + 0.27)
        & (y >= z("floor") - 0.03)
    )
    viable = (valid | (t > z("lead"))).all(-1)
    # The board cannot tell whether the damage surface extends beyond a contact point.
    # Return two estimates and an explicit unknown flag, not a label of safety.
    return_x = (x * key).sum(-1)
    return_y = ((y - z("floor")) * key).sum(-1)
    height = (y - z("y0")).abs() <= 0.6
    near = (x - z("x0")).abs() <= 1.2 + jitter[..., 2] * 0.08
    nominal = z("history_hp") * (1 + jitter[..., 3] * 0.05)
    value = lambda flag: ((flag * nominal) * key).sum(-1)
    return torch.stack(
        [
            return_x.expand_as(viable),
            return_y.expand_as(viable),
            viable.double(),
            value(height & near),
            value(height).expand_as(viable),
            (close & (t <= z("lead"))).sum(-1).double(),
            (z("dx").abs() - (z("dx") - x).abs()).mul(key).sum(-1).expand_as(viable),
        ],
        -1,
    )


def run(out, dev):
    rows = [r for r in csvread(out / "local.csv") if int(r["eligible"])]
    data = branches(rows, dev)
    if dev == "cuda":
        torch.cuda.synchronize()
    cpu = data.cpu().numpy()
    np.testing.assert_allclose(
        cpu[:, 0, 0, 0], [float(q["travel"]) for q in rows], atol=0.061, rtol=0
    )
    assert not any(not np.isfinite(m).all() for m in cpu)
    np.savez_compressed(out / "branches.npz", metrics=cpu)
    report = []
    for j, name in enumerate(
        ["actual_to_contact", "brake", "left", "right", "left_then_right", "right_then_left"]
    ):
        for i, q in enumerate(rows):
            m = cpu[i, :, j, :]
            report.append(
                dict(
                    phase=q["phase"],
                    id=q["id"],
                    tick=q["tick"],
                    method=name,
                    lead=q["lead"],
                    observed_hp=q["observed"],
                    offset=round(float(m[0, 0]), 5),
                    height_over_floor=round(float(m[:, 1].mean()), 5),
                    feasible=float(m[:, 2].mean()),
                    point_cost=round(float(m[:, 3].mean()), 5),
                    height_cost=round(float(m[:, 4].mean()), 5),
                    crowded_ticks=round(float(m[:, 5].mean()), 4),
                    progress_x=round(float(m[:, 6].mean()), 5),
                    decision="unknown_after_contact",
                )
            )
    csvout(out / "counterfactuals.csv", report)
    print("local branch tensor", cpu.shape, "verified safe labels", 0)
    for k, part in group(report, "method"):
        print(
            k,
            sum(q["feasible"] == 1 for q in part),
            sum(q["point_cost"] < q["height_cost"] for q in part),
        )


if __name__ == "__main__":
    run(OUT, "cuda")
