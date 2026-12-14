"""Post-lock observation sensitivity. No actuated or adaptive rollouts."""

from collections import Counter
import numpy as np
from shared5 import OUT, actors, act, csvout, read, csvread
from tables5 import stats


def analyze(folder, batches):
    weights = actors(True)
    result = []
    out = []
    groups = {
        "face_line": [16, 22, 28, 34],
        "wind_and_urgency": [11, 18, 19, 20, 21, 30, 31, 32, 33],
        "distance_and_range": [14, 15, 23, 26, 27, 35],
        "hp": [13, 25],
        "player": [*range(11)],
        "previous": [*range(36, 72)],
    }
    for stage, (trials, raw, sim) in batches.items():
        diff = {int(r["id"]): r for r in csvread(folder / f"{stage}-differences.csv")}
        for t, s in zip(trials, sim, strict=True):
            i = t["id"]
            policy = t["policy"]
            if not diff.get(i, {}).get("first_cmd"):
                continue
            k = int(diff[i]["first_cmd"]) - 1
            a, b = raw[i]["decisions"][k // 4], s["decisions"][k // 4]
            assert a["code"] != b["code"]
            x = np.asarray(a["obs"], np.float32)
            y = np.asarray(b["obs"], np.float32)
            for name, idx in groups.items():
                live = x.copy()
                pred = y.copy()
                live[idx] = y[idx]
                pred[idx] = x[idx]
                result.append(
                    dict(
                        stage=stage,
                        id=i,
                        policy=policy,
                        name=t["name"],
                        binding=t["binding"],
                        lead=t["lead"],
                        live_loss=t["summary"]["loss"],
                        sim_loss=s["summary"]["loss"],
                        first_cmd=k + 1,
                        group=name,
                        live_code=a["code"],
                        sim_code=b["code"],
                        live_replaced=act(policy, live, weights)[0],
                        sim_replaced=act(policy, pred, weights)[0],
                    )
                )
    csvout(folder / "sensitivity.csv", result)
    return result
