"""Replay frozen test arms on CPU/GPU. Keep an owned copy per policy batch.

On CPU numpy() shares the runner output buffer. CUDA already copies to host.
Keep the sealed heldout54 GPU experiment intact for historical reproducibility.
"""

from heldout54 import trials, read, CFG, batch, load_actor, Runner, np, summary, FIELDS, csvout


def owned(result):
    return result.copy()


def test(out, dev):
    data = read(CFG / "independent.json")
    b = batch(data, dev)
    actor = load_actor(dev)
    cases = trials()
    r = Runner(3 * len(data), dev, actor, b)
    assert len(cases) % 3 == 0
    vals = np.concatenate(
        [
            owned(r.run(b, [q[1] for q in cases[i : i + 3]], [q[2] for q in cases[i : i + 3]]))
            for i in range(0, len(cases), 3)
        ]
    )
    rows = []
    detail = []
    for (name, theta, _), metrics in zip(cases, vals):
        q = dict(policy=name, **summary(metrics))
        rows.append(q)
        detail.extend(
            dict(policy=name, condition=i, group=data[i]["group"], **dict(zip(FIELDS, map(int, m))))
            for i, m in enumerate(metrics)
        )
        print(name, q["win"], q["clean"], q["loss"], q["p95"], q["switches"])
    csvout(out / "policies.csv", rows)
    csvout(out / "heldout.csv", detail)
    csvout(
        out / "worst.csv",
        sorted(
            [r for r in detail if r["policy"] == "tuned"],
            key=lambda q: (q["win"], -q["loss"], -q["frames"]),
        )[:20],
    )
    return rows
