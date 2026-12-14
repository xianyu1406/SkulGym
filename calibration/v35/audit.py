"""Replay all old blind cases only as regression, including the supplied independent CSV."""

import csv
import json
import sys

import torch
from plan import OUT, ROOT

sys.path.insert(0, str(ROOT / "calibration/v3"))
sys.path.insert(0, str(ROOT / "calibration"))
from controls import SharedWindow
from data import load
from eval_combat import batch
from policy import live_policy

from skulgym import Rules, SkulGym
from skulgym.first_hit.interface import Binding
from skulgym.first_hit.targets import SceneBinding, policy


def run(output=OUT):
    output.mkdir(exist_ok=True, parents=True)
    with (OUT / "SkulGym-V3-blind-audit.csv").open(encoding="utf-8-sig") as f:
        table = {r["盲测原始文件"]: r for r in csv.DictReader(f)}
    raw = json.loads((ROOT / "reports-v3/final/events.json").read_text())
    events = {e["file"]: e for e in raw if e["profile"] != "targets" and e["split"] == "blind"}
    assert len(events) == len(table) == 76
    measured = []
    examples = []
    blind = list(load("blind"))
    for profile in ("archer", "ent", "entry"):
        ts = [t for t in blind if table[t.key]["模拟场景"] == profile]
        states, *_ = batch(ts, profile, "cpu")
        e = SkulGym(len(ts), "cpu", config=Rules.load(ROOT / f"configs/v3/{profile}.json"))
        e.state.copy_(torch.from_numpy(states[0]))
        bound = SceneBinding.bind(e)
        win = SharedWindow(e)
        obs = []
        valid = []
        for s in states:
            e.state.copy_(torch.from_numpy(s))
            x, m = policy(e, win, bound)
            obs.append(x)
            valid.append(m)
        x, m = torch.stack(obs).numpy(), torch.stack(valid).numpy()
        for k, t in enumerate(ts):
            a = table[t.key]
            r = events[t.key]
            old = t.states[0]["enemyIds"][:2]
            new = Binding.bind(t.states[0], profile)
            live, lv = live_policy(t.states, binding=new)
            prior, pv = live_policy(t.states, targets=old)
            n = len(t.states)
            assert int(a["动作后帧数"]) == n - 1
            assert int(a["首次状态分歧帧"] or -1) == (r["first"]["tick"] if r["first"] else -1)
            for category, name in (
                ("战斗起手", "attack"),
                ("对敌扣血", "hit"),
                ("自身受击", "hurt"),
                ("接触回避", "evade"),
            ):
                for suffix, key in (("匹配", "tp"), ("漏判", "fn"), ("误判", "fp")):
                    assert int(a[category + suffix]) == r["score"][name][key]
            before = int((pv[:, 15] != m[:n, k, 15]).sum())
            after = int((lv[:, 15] != m[:n, k, 15]).sum())
            assert before == int(a["第二目标有效性不一致帧数含初态"])
            if profile != "entry":
                assert abs(float(prior[0, 13]) - float(a["真机默认第一目标初始相对X"])) < 2e-5
                assert (
                    abs(float(live[0, 13]) - float(a["真机按仿真敌人类型选择后初始相对X"])) < 2e-5
                )
                assert abs(float(x[0, k, 13]) - float(a["仿真第一目标初始相对X"])) < 2e-5
            measured.append(
                dict(
                    file=t.key,
                    scene=profile,
                    legacy_type=(t.states[0]["enemyNames"] or [""])[0],
                    selected=(new.names or [""])[0],
                    ids=str(new.ids),
                    old_dx=float(prior[0, 13]),
                    live_dx=float(live[0, 13]),
                    sim_dx=float(x[0, k, 13]),
                    before=before,
                    after=after,
                    initial_error=abs(float(x[0, k, 13] - live[0, 13])),
                    hp_error=r["hp_error"],
                )
            )
            first = (r["first"] or {}).get("tick", n)
            for j in range(n):
                if j == 0 or j == first - 1 or (j < n - 1 and t.actions[j]):
                    examples.append(
                        dict(
                            file=t.key,
                            tick_before=j,
                            next=t.actions[j] if j < n - 1 else None,
                            live=live[j].tolist(),
                            sim=x[j, k].tolist(),
                            live_valid=lv[j].tolist(),
                            sim_valid=m[j, k].tolist(),
                        )
                    )
    with (output / "binding.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(measured[0]))
        w.writeheader()
        w.writerows(measured)
    (output / "before-actions.json").write_text(json.dumps(examples), encoding="utf8")
    print(
        "verified",
        len(measured),
        "before/after",
        sum(x["before"] for x in measured),
        sum(x["after"] for x in measured),
    )
    print(measured[0])


if __name__ == "__main__":
    run()
