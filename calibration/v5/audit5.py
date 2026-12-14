"""Replay each saved reading, input edge, damage callback and model call without the live client."""

import gzip, csv, json
from collections import Counter
import numpy as np
import torch
from shared5 import (
    OUT,
    V41,
    CFG,
    read,
    write,
    rows,
    verify,
    sha,
    keyhash,
    History,
    expand,
    act,
    actors,
    csvout,
    switch_history,
)
from score5 import ordered, score, callbacks
from batch5 import Engine, L
from simulation5 import bank_for
from search5 import load_actor


def check_episode(t, weights, stage):
    file = OUT / stage / t["file"]
    assert t["sha256"] == sha(file)
    sequence = rows(file)
    setup = sequence[0]
    assert all(t[k] == v for k, v in setup.items() if k != "kind")
    prep = [r for r in sequence if r["kind"] == "prep"]
    if not any(r["kind"] == "initial" for r in sequence):
        assert t["summary"]["technical"]
        return {}, [], []
    assert keyhash([q["cmd"] for q in prep]) == t["hash"]
    spawn = next(v for v in sequence if v["kind"] == "spawn")
    init = next(v for v in sequence if v["kind"] == "initial")
    frames = [r for r in sequence if r["kind"] == "frame"]
    decisions = [r for r in sequence if r["kind"] == "decision"]
    ids = t["ids"]
    assert ids == spawn["ids"] and len(set(ids)) == 2
    for v in ids:
        assert spawn["state"]["enemyNames"][spawn["state"]["enemyIds"].index(v)] == "Ent"
    assert (
        spawn["state"]["map"] == "05(Clone)"
        and not spawn["state"]["items"]
        and not any(spawn["state"]["traits"])
    )
    assert (
        t["slot"] == {"near": t["near"], "far": 1 - t["near"], "slot0": 0, "slot1": 1}[t["binding"]]
    )
    assert t["near"] == min(
        range(2),
        key=lambda k: sum(init["visible"]["objects"][k][axis] ** 2 for axis in ("dx", "dy")),
    )
    assert len(frames) <= t["limit"] and [q["t"] for q in decisions] == list(
        range(0, len(frames), 4)
    )
    hist = History()
    for f in prep:
        hist.tick(f["dash"], f["visible"]["dash_ready"])
    assert (hist.window, hist.uses) == (init["window"], init["uses"])
    prior = init
    vx = 0.0
    priority = t["slot"]
    killed = set()
    pairs = []
    events = []
    damage = 0
    for decision in decisions:
        j = decision["t"]
        assert priority == decision["slot"]
        x = hist.observe(ordered(prior["visible"], priority), vx, prior["cd"])
        np.testing.assert_allclose(x, decision["obs"], atol=2e-5)
        code, logit = act(t["policy"], x, weights)
        assert code == decision["code"] and np.allclose(logit, decision["logits"], atol=2e-5)
        if t["policy"] != "guard":
            pairs.append((x, logit))
        hist.commit(x, code)
        span = frames[j : j + 4]
        assert [q["cmd"] for q in span] == expand(code, 4)[: len(span)]
        for k, f in enumerate(span, j + 1):
            assert f["unity"] == init["unity"] + k and f["game"] == init["game"] + k
            assert f["held"] == f["cmd"] % 3 + (
                32 if f["cmd"] in (6, 7, 8) else 64 if f["cmd"] >= 9 else 0
            )
            assert f["world"]["room"] == init["world"]["room"] and f["world"]["map"] == "05(Clone)"
            assert [a["id"] for a in f["actors"]] == ids
            assert priority == f["before"]
            hist.tick(f["dash"], f["visible"]["dash_ready"])
            ev = callbacks(f, ids)
            assert all(ev[key] == f[key] for key in ev)
            assert abs(ev["hp_loss"] - f["loss"]) < 1e-5
            damage += ev["hp_loss"]
            assert not killed or len(killed) == 1
            for i, v in enumerate(ids):
                if f["kills"] & (1 << i):
                    assert v not in killed
                    # An independently joined health chain and onDie are both required.
                    c = [
                        e
                        for e in f["events"]
                        if e["kind"] == "health"
                        and e["src"] == t["player"]
                        and e["dst"] == v
                        and e["hp"] == 0
                        and e["amount"] > 0
                    ]
                    assert any(
                        e["kind"] == "death" and e["dead"] and e["src"] == v for e in f["events"]
                    )
                    assert any(
                        e["kind"] == "prehp"
                        and e["hp"] > 0
                        and all(e[d] == h[d] for d in ("src", "dst", "move", "shot"))
                        for h in c
                        for e in f["events"]
                    )
                    killed.add(v)
            if ids[priority] in killed and len(killed) < 2:
                priority = 1 - priority
                hist.previous = switch_history(hist.previous)
            assert priority == f["after"]
            for e in f["events"]:
                if e["kind"] in ("death", "health", "prehp", "cast", "start", "end"):
                    events.append(
                        [
                            stage,
                            t["id"],
                            k,
                            k - t["lead"],
                            f["before"],
                            f["after"],
                            *[
                                e[q]
                                for q in "unity kind src dst move shot clip amount hp evading immune dead".split()
                            ],
                        ]
                    )
        vx = (span[-1]["footX"] - prior["footX"]) / sum(q["dt"] for q in span)
        prior = span[-1]
    outcome = score(t["slot"], frames, t["limit"], t["lead"], t["reason"])
    assert outcome == t["summary"] and abs(outcome["loss"] - damage) < 1e-5
    assert not outcome["kill"] or (len(killed) == 2 and frames[-1]["hp"] > 0)
    assert not outcome["clean"] or not damage
    return dict(initial=init, frames=frames, decisions=decisions), pairs, events


def audit(stage, folder, device="cpu"):
    lock = verify(stage)
    session = read(OUT / stage / "session.json")
    assert all(
        session[k] for k in ("isolated", "game_exited", "matched", "save_unchanged", "removed")
    )
    assert session["started"] > lock["locked"] and session["freeze"] == sha(
        OUT / f"{stage}-lock.json"
    )
    assert session["actor"] == session["actor_after"] == lock["frozen"]
    assert session["candidate"] == session["candidate_after"] == lock["candidate"]
    trials = session["trials"]
    raw = {}
    weights = actors(stage == "final")
    calls = {n: [] for n in weights}
    index = []
    with gzip.open(folder / f"{stage}-events.csv.gz", "wt", encoding="utf8", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            "stage id tick aligned_tick priority_before priority_after unity event src dst instance shot clip amount hp evading immune dead".split()
        )
        for t, assignment in zip(trials, read(OUT / f"{stage}-order.json"), strict=True):
            assert all(t[k] == v for k, v in assignment.items())
            data, logits, evs = check_episode(t, weights, stage)
            if data:
                raw[t["id"]] = data
            if logits:
                calls[t["policy"]].extend(logits)
            writer.writerows(evs)
            index.append(
                {k: v for k, v in t.items() if k != "summary"} | dict(status=t["summary"]["status"])
            )
    csvout(folder / f"{stage}-index.csv", index)
    parity = {}
    for name, vals in calls.items():
        net = load_actor((V41 if name == "frozen" else OUT) / "model/agent.pt", device)
        x = torch.as_tensor(np.array([a for a, b in vals]), device=device)
        if name == "frozen":
            x[:, 72:] = 0
        with torch.no_grad():
            pred = net.actor(x).cpu().numpy()
        ref = np.array([b for a, b in vals])
        error = float(abs(pred - ref).max())
        mismatch = int((pred.argmax(1) != ref.argmax(1)).sum())
        # The actual deployment uses the recorded NumPy argmax. Report rather than
        # drop any different near-tied choices in the PyTorch cross-check.
        parity[name] = dict(n=len(vals), max_error=error, different=mismatch)
        assert error < 0.0001
    counts = dict(
        allocated=len(trials),
        files=len(raw),
        ticks=sum(len(q["frames"]) for q in raw.values()),
        decisions=sum(len(q["decisions"]) for q in raw.values()),
        parity=parity,
        dt_flags=sum(abs(f["dt"] - 1 / 60) > 1e-5 for q in raw.values() for f in q["frames"]),
    )
    print(stage, counts, flush=True)
    write(
        folder / f"{stage}-integrity.json",
        counts | dict(session={k: v for k, v in session.items() if k != "trials"}),
    )
    return trials, raw


def gaps(stage, folder, trials, raw, sims, device):
    bank, _, order = bank_for(stage, device)
    indices = [t["id"] for t in trials if t["id"] in raw and raw[t["id"]]["frames"]]
    ix = torch.tensor(indices, device=device)
    e = Engine(len(indices), device, repeat=1)
    slots = torch.tensor([trials[i]["slot"] for i in indices], device=device, dtype=torch.int32)
    e.load((bank[0].index_select(0, ix), bank[1].index_select(0, ix), slots))
    n = max(len(raw[i]["frames"]) for i in indices)
    commands = torch.tensor(
        [[f["cmd"] for f in raw[i]["frames"]] + [0] * (n - len(raw[i]["frames"])) for i in indices],
        device=device,
    ).T
    tape = torch.cat([e.tick(a).clone() for a in commands], 1).cpu().numpy()
    diff = []
    with gzip.open(folder / f"{stage}-frames.csv.gz", "wt", encoding="utf8", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            "id tick aligned cmd_live cmd_closed slot_live slot_closed slot_fixed x_live x_closed x_fixed hp_live hp_closed hp_fixed enemy0_live enemy0_closed enemy0_fixed enemy1_live enemy1_closed enemy1_fixed loss_live loss_closed loss_fixed".split()
        )
        for i, y in zip(indices, tape, strict=True):
            r = raw[i]
            g = sims[i]
            t = trials[i]
            a = [r["initial"], *r["frames"]]
            b = [g["initial"], *g["frames"]]

            def first(predicate, pairs=list(zip(a, b, strict=False))):
                return next((k for k, (u, v) in enumerate(pairs) if predicate(u, v)), None)

            limit = min(len(a) - 1, int(y[:, 0].sum()))
            dx = abs(np.array([v["x"] for v in a[1 : limit + 1]]) - y[:limit, 2] / 1000 + 5)
            shifted = np.flatnonzero(dx > 0.005)

            def us(f):
                return next((j for j, v in enumerate(f[1:], 1) if v["loss"] > 0), None)

            sub = dict(
                id=i,
                split=t["split"],
                name=t["name"],
                policy=t["policy"],
                rep=t["rep"],
                binding=t["binding"],
                lead=t["lead"],
                live_slot=t["slot"],
                sim_slot=g["slot"],
                live_near=t["near"],
                sim_near=g["near"],
                slot_match=t["slot"] == g["slot"],
                order_match=t["near"] == g["near"],
                first_cmd=first(lambda u, v: u.get("cmd", 0) != v.get("cmd", 0)),
                first_x=first(lambda u, v: abs(u["x"] - v["x"]) > 0.005),
                first_hp=first(
                    lambda u, v: any(
                        q["hp"] != w["hp"] for q, w in zip(u["actors"], v["actors"], strict=True)
                    )
                ),
                first_wind=first(
                    lambda u, v: any(
                        q["wind"] != w["wind"]
                        for q, w in zip(u["actors"], v["actors"], strict=True)
                    )
                ),
                first_switch=first(lambda u, v: u.get("after") != v.get("after")),
                live_hurt=us(a),
                sim_hurt=us(b),
                fixed_n=limit,
                fixed_dx=int(shifted[0]) + 1 if len(shifted) else None,
                fixed_mae=round(float(dx.mean()), 8) if limit else None,
                fixed_loss=int(y[:limit, [19, 30]].sum()),
                fixed_hurt=next((j + 1 for j, q in enumerate(y[:limit]) if q[19] + q[30]), None),
            )
            for k in (
                "first",
                "second",
                "switch_frame",
                "hit_delay",
                "finish_delay",
                "loss",
                "post_loss",
                "clean",
            ):
                sub["live_" + k] = t["summary"][k]
                sub["sim_" + k] = g["summary"][k]
            diff.append(sub)
            for j, f in enumerate(a[1:], 1):
                z = b[j] if j < len(b) else {}
                fixed = y[j - 1] if j <= limit else None
                fields = [
                    i,
                    j,
                    j - t["lead"],
                    f["cmd"],
                    z.get("cmd"),
                    f["after"],
                    z.get("after"),
                    fixed[34] if fixed is not None else None,
                    f["x"],
                    z.get("x"),
                    fixed[2] / 1000 - 5 if fixed is not None else None,
                    f["hp"],
                    z.get("hp"),
                    fixed[4] if fixed is not None else None,
                ]
                for k in (0, 1):
                    fields.extend(
                        [
                            f["actors"][k]["hp"],
                            z["actors"][k]["hp"] if z else None,
                            fixed[12 + 11 * k] if fixed is not None else None,
                        ]
                    )
                writer.writerow(
                    [
                        *fields,
                        f["loss"],
                        z.get("loss"),
                        fixed[19] + fixed[30] if fixed is not None else None,
                    ]
                )
    csvout(folder / f"{stage}-differences.csv", diff)
    return diff
