"""Independent same-input comparison. Simulation receives only the opening keys."""

from common41 import ROOT, OUT, CFG, check_session, rows, csvout, read, write, sha
from analyze import sim_events, score, extract
import numpy as np
import torch
from skulgym.duel.core import Engine as Old
from skulgym.duel41.core import Engine, L


def sources(label):
    m = check_session(label)
    assert m["plan_sha"] == sha(CFG / (label + ".json"))
    for t in m["trials"]:
        data = rows(OUT / label / t["file"])
        yield data[0]["case"], [r["s"] for r in data]


def rollout(cases, device, backend="warp", old=False, override=None):
    e = (Old if old else Engine)(len(cases), device, backend, 1, override=override)
    count = max(len(c["keys"]) for c in cases)
    keys = torch.tensor(
        [c["keys"] + [0] * (count - len(c["keys"])) for c in cases], device=device
    ).T
    logs = []
    for a in keys:
        x = e.tick(a)[:, 0]
        logs.append(torch.cat([x, e.s[:, [L.DCD, L.COMBO]], e.w[:, [9, 18]]], 1))
    return torch.stack(logs, 1).cpu().numpy()


def compare(label, folder, device="cuda"):
    sample = list(sources(label))
    cases = [c for c, d in sample]
    out = []
    overall = {}
    for old in (True, False):
        name = "v4" if old else "v41"
        values = rollout(cases, device, old=old)
        if device == "cuda":
            np.testing.assert_array_equal(values, rollout(cases, "cpu", "rust", old))
        diffs = []
        counts = {}
        fac = []
        knocks = []
        ready = []
        cd = []
        chain = []
        dash = []
        for (case, raw), log in zip(sample, values, strict=True):
            y = log[: len(raw) - 1]
            b = next((i for i, r in enumerate(raw) if r["motionClip"] == "AttackB"), None)
            x = np.array([r["x"] for r in raw[1:]]) - (y[:, 2] / 1000 - 5)
            mismatch = np.flatnonzero(abs(x) > 0.005)
            true = extract(raw)[0]
            sim = sim_events(y)
            row = dict(
                version=name,
                name=case["name"],
                first_dx_005=int(mismatch[0]) + 1 if mismatch.size else None,
                b=b,
                mae=None,
                worst=None,
            )
            if b:
                diff = abs(x[b - 1 : b + 10])
                diffs.extend(diff)
                row.update(mae=float(diff.mean()), worst=float(diff.max()))
            for key in ("wind", "cast", "hit", "hurt", "touch", "evade", "interrupted"):
                r = score(true[key], sim[key])
                for metric in ("tp", "fn", "fp"):
                    k = key + "_" + metric
                    counts[k] = counts.get(k, 0) + r[metric]
                    row[k] = r[metric]
            ids = raw[0]["enemyIds"][:2]
            h = 0
            ns = 0
            bad = []
            for j, r in enumerate(raw[1:]):
                on = any(
                    ev["kind"] == "start" and ev["src"] == r["playerId"] and ev["tag"] == "Dash"
                    for ev in r["events"]
                )
                if on:
                    ns = 2 if h else 1
                    h = 0 if ns == 2 else 24
                else:
                    h = max(0, h - 1)
                if not h and r["dashReady"]:
                    ns = 0
                if case["name"].startswith("cd"):
                    ready.append(r["dashReady"] == bool(y[j, 33] == 0))
                    cd.append(abs(round(r["dashCd"] * 42) - int(y[j, 33])))
                    dash.append(bool(y[j, 6] == 7) == on)
                    if not old:
                        chain.append((int(y[j, 35]), int(y[j, 36])) == (h, ns))
                for a, who in enumerate(ids):
                    if who not in r["enemyIds"]:
                        continue
                    k = r["enemyIds"].index(who)
                    if r["enemyMotionClips"][k].startswith("Hit") and y[j, 12 + 11 * a] > 0:
                        face = r["enemies"][13 * k + 6] == y[j, 14 + 11 * a]
                        fac.append(face)
                        knocks.append(
                            abs(r["x"] + r["enemies"][13 * k] - (y[j, 11 + 11 * a] / 1000 - 5))
                        )
                        if not face:
                            bad.append(j + 1)
            row["first_hit_face_error"] = bad[0] if bad else None
            out.append(row)
        report = dict(
            n=len(cases),
            b_frames=len(diffs),
            mae=float(np.mean(diffs)),
            p95=float(np.percentile(diffs, 95)),
            hit_faces=[int(sum(fac)), len(fac)],
            enemy_hit_x_mae=float(np.mean(knocks)),
            ready=[int(sum(ready)), len(ready)],
            cooldown_max_error=max(cd),
            cooldown_exact=int(np.count_nonzero(np.array(cd) == 0)),
            onset=[sum(dash), len(dash)],
            chain=[sum(chain), len(chain)],
            events=counts,
        )
        print(name, report)
        overall[name] = report
    csvout(folder / (label + "-paired.csv"), out)
    write(folder / (label + "-audit.json"), overall)
    return overall


if __name__ == "__main__":
    import sys

    compare(sys.argv[1], OUT / "results")
