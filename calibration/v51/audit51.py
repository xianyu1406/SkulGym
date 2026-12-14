"""Recompute observation order, neural scores, controller calls, switch types and lethal callbacks."""

from common51 import OUT, OLD, CFG, ROOT, verify, validate, read, rows, sha, keyhash, csvout, write
from policy51 import policies, decision, alternate, expand, pair_features, CODES
from evaluation51 import alternate_net
from score51 import score, next_damage
from score5 import callbacks, ordered
from online41 import History
from batch51 import low_actor, high_actor
import numpy as np
import torch
import json, csv, gzip


def verify_episode(t, nets, label="live"):
    path = OUT / label / t["file"]
    assert sha(path) == t["sha256"]
    data = rows(path)
    assert all(t[k] == v for k, v in data[0].items() if k != "kind")
    initial = next((r for r in data if r["kind"] == "initial"), None)
    if not initial:
        assert t["summary"]["technical"]
        return {}, [], []
    spawn = next(r for r in data if r["kind"] == "spawn")
    assert (
        spawn["state"]["map"] == "05(Clone)"
        and not any(spawn["state"]["traits"])
        and not spawn["state"]["items"]
    )
    prep = [r for r in data if r["kind"] == "prep"]
    assert keyhash([p["cmd"] for p in prep]) == t["hash"]
    frames = [r for r in data if r["kind"] == "frame"]
    calls = [r for r in data if r["kind"] == "decision"]
    assert [c["t"] for c in calls] == list(range(0, len(frames), 4)) and len(frames) <= t["limit"]
    ids = spawn["ids"]
    assert len(set(ids)) == 2 and ids == t["ids"]
    for i in ids:
        assert spawn["state"]["enemyNames"][spawn["state"]["enemyIds"].index(i)] == "Ent"
    h = History()
    for fr in prep:
        h.tick(fr["dash"], fr["visible"]["dash_ready"])
    assert (h.window, h.uses) == (initial["window"], initial["uses"])
    old = initial
    vx = 0
    age = 0
    slot = t["near"]
    alive = {0, 1}
    damage = 0
    events = []
    check = []
    models = alternate_net(nets, t)
    assert slot == min(
        range(2), key=lambda j: sum(initial["visible"]["objects"][j][d] ** 2 for d in ("dx", "dy"))
    )
    for c in calls:
        start = c["t"]
        assert (c["prior"], c["age"]) == (slot, age)
        assert c["candidates"] == [ids[slot], ids[1 - slot]]
        x = h.observe(ordered(old["visible"], slot), vx, old["cd"])
        np.testing.assert_allclose(c["obs"], x, atol=0.00001)
        result = decision(x, t["policy"], models, start == 0, age)
        for k, v in result.items():
            if k == "values":
                np.testing.assert_allclose(c[k], v, atol=0.00002)
            else:
                assert c[k] == v, (k, c[k], v)
        if c["swap"]:
            assert all(c["available"]) and len(alive) == 2
            slot = 1 - slot
        assert c["selected"] == slot and c["chosen_id"] == ids[slot]
        assert c["active"] == bool(c["swap"] and start)
        if start == 0:
            assert t["slot"] == slot
        selected = alternate(x) if c["swap"] else x
        if t["policy"] not in ("guard", "idle"):
            check.append(
                (
                    t.get("arm", t["policy"]),
                    selected,
                    c["category"],
                    c["values"],
                    pair_features(x, start == 0, age),
                    c["threshold"],
                    c["swap"],
                    start == 0,
                    all(c["available"]),
                )
            )
        h.commit(selected, c["code"])
        age = 1 if c["active"] else min(4, age + 1)
        span = frames[start : start + 4]
        assert [r["cmd"] for r in span] == expand(c["code"], 4)[: len(span)]
        for tick, f in enumerate(span, start + 1):
            assert f["game"] == initial["game"] + tick and f["unity"] == initial["unity"] + tick
            assert f["held"] == f["cmd"] % 3 + (
                32 if 6 <= f["cmd"] <= 8 else 64 if f["cmd"] >= 9 else 0
            )
            assert f["before"] == slot and [a["id"] for a in f["actors"]] == ids
            assert (
                f["world"]["map"] == "05(Clone)" and f["world"]["room"] == initial["world"]["room"]
            )
            derived = callbacks(f, ids)
            assert all(f[k] == v for k, v in derived.items())
            assert abs(derived["hp_loss"] - f["loss"]) < 0.00001
            damage += f["loss"]
            h.tick(f["dash"], f["visible"]["dash_ready"])
            for i, v in enumerate(ids):
                if derived["kills"] & (1 << i):
                    assert i in alive and derived["dealt"][i] > 0
                    alive.remove(i)
                    assert any(
                        e["kind"] == "death" and e["dead"] and e["src"] == v for e in f["events"]
                    )
            if slot not in alive and alive:
                slot = next(iter(alive))
                p = h.previous
                h.previous = np.concatenate([p[:12], p[24:36], p[12:24]])
            assert slot == f["after"]
            for ev in f["events"]:
                if ev["kind"] in ("death", "start", "cast", "end", "health", "prehp"):
                    events.append(
                        [
                            label,
                            t["id"],
                            tick,
                            f["before"],
                            f["after"],
                            *[
                                ev[z]
                                for z in "unity kind src dst move shot clip amount hp evading immune dead".split()
                            ],
                        ]
                    )
        vx = (span[-1]["footX"] - old["footX"]) / sum(f["dt"] for f in span)
        old = span[-1]
    s = score(t["slot"], frames, calls, t["limit"], t["lead"], t["reason"])
    assert s == t["summary"] and abs(damage - s["loss"]) < 0.00001
    assert not s["kill"] or (not alive and frames[-1]["hp"] > 0)
    assert not s["clean"] or damage == 0
    return dict(initial=initial, frames=frames, decisions=calls), check, events


def network_checks(calls, device):
    actor = low_actor(device)
    inp = torch.tensor(np.array([q[1] for q in calls]), device=device)
    with torch.no_grad():
        actual = actor(inp).argmax(1).cpu().numpy()
    ref = np.array([q[2] for q in calls])
    result = dict(low=dict(n=len(calls), different=int((actual != ref).sum())))
    for label in ("active", "opening", "hold_active", "cost_active"):
        chosen = [q for q in calls if q[0] == label]
        if not chosen:
            continue
        features = torch.tensor(np.array([q[4] for q in chosen]), device=device)
        # hold_active uses the opening-only gate with the *active* scorer.
        role = "opening" if label == "opening" else "active"
        model = high_actor(OUT / "model" / (role + ".pt"), device)
        with torch.no_grad():
            scores = model.scorer(features).squeeze(-1).cpu().numpy()
        target = np.array([q[3] for q in chosen])
        decision_mask = np.array([bool(q[8] and (q[7] or label in ("active","cost_active"))) for q in chosen])
        predicted = (scores[:, 1] > scores[:, 0] + np.array([q[5] for q in chosen])) & decision_mask
        result[label] = dict(
            n=len(chosen),
            choices=int(decision_mask.sum()),
            max_error=float(abs(scores - target).max()),
            different=int((predicted != np.array([q[6] for q in chosen])).sum()),
        )
        assert result[label]["max_error"] < 1e-4
    assert all(v["different"] == 0 for v in result.values()),result
    return result


def audit(folder, device="cpu", label="live"):
    spec = verify()
    is_extra = label != "live"
    lock = OUT / (label + "-lock.json" if is_extra else "freeze.json")
    if is_extra:
        spec = read(lock)
        validate(spec["files"])
    m = read(OUT / label / "session.json")
    plan = read(OUT / (label + "-order.json" if is_extra else "order.json"))
    assert m["started"] > spec["locked"] and m["actor"] == m["actor_after"] == spec["low"]
    assert m["selectors"] == m["selectors_after"] == spec["selectors"] and m["freeze"] == sha(lock)
    assert all(m[k] for k in ("matched", "game_exited", "removed", "save_unchanged", "isolated"))
    trials = m["trials"]
    nets = policies()
    raw = {}
    index = []
    signals = []
    with gzip.open(
        folder / (label + "-events.csv.gz"), "wt", encoding="utf8", newline=""
    ) as stream:
        w = csv.writer(stream)
        w.writerow(
            "stage trial tick before after unity event source destination instance shot clip amount hp evading immune dead".split()
        )
        for t, q in zip(trials, plan, strict=True):
            assert all(t[k] == v for k, v in q.items())
            tape, calls, events = verify_episode(t, nets, label)
            raw[t["id"]] = tape
            signals += calls
            w.writerows(events)
            index.append(
                dict(
                    stage=label,
                    **{k: v for k, v in t.items() if k != "summary"},
                    status=t["summary"]["status"],
                )
            )
    csvout(folder / (label + "-index.csv"), index)
    checked = network_checks(signals, device)
    receipt = dict(
        n=len(trials),
        frames=sum(len(x.get("frames", [])) for x in raw.values()),
        decisions=sum(len(x.get("decisions", [])) for x in raw.values()),
        networks=checked,
        timing_flags=sum(
            abs(f["dt"] - 1 / 60) > 1e-5 for x in raw.values() for f in x.get("frames", [])
        ),
        session={k: v for k, v in m.items() if k != "trials"},
    )
    write(folder / (label + "-integrity.json"), receipt)
    print(
        "verified",
        label,
        receipt["n"],
        receipt["frames"],
        receipt["decisions"],
        checked,
        flush=True,
    )
    return trials, raw


def decision_rows(t, r, domain, stage):
    calls = r.get("decisions", [])
    fr = r.get("frames", [])
    ids = t.get("ids", [0, 1])
    outcome = t["summary"]
    targets = next_damage(calls, fr)
    previous = None
    for c in calls:
        j = c["t"]
        key = c["code"]
        f = c["selected"]
        p = c["prior"]
        active = c["active"]
        x = c["obs"]
        p0 = 0 if p == 0 else 1
        by_slot = [p, 1 - p]
        a, b = c["choices"]
        row = dict(
            stage=stage,
            domain=domain,
            id=t["id"],
            arm=t.get("arm", t["policy"]),
            name=t["name"],
            rep=t["rep"],
            cohort=t["cohort"],
            tick=j,
            slotA=ids[0],
            slotB=ids[1],
            prior_id=ids[p],
            selected_id=ids[f],
            selected_slot=f,
            event="initial"
            if j == 0
            else "active"
            if active
            else "keep"
            if all(c["available"])
            else "single_or_missing",
            urgent=c["urgent"],
            threshold=c["threshold"],
            code=key,
            category=c["category"],
            keep_code=a,
            swap_code=b,
            would_change=a != b,
            actual_change=bool(active and a != b),
            new_category=bool(active and a // 3 != b // 3),
            rapid_return=bool(active and previous != None and j - previous <= 12),
            incoming_cd=round(x[72] * 42),
            loss_in_window=sum(v["loss"] for v in fr[j : j + 4]),
            forced_in_window=any(v["before"] != v["after"] for v in fr[j : j + 4]),
            episode_loss=outcome["loss"],
            dual=outcome["second"],
            **targets[j],
        )
        for i, k in enumerate(("A", "B")):
            index = by_slot.index(i)
            offset = 12 + 12 * index
            row[k + "_score"] = c["values"][index]
            row[k + "_available"] = c["available"][index]
            for d, name in (
                (1, "hp"),
                (2, "dx"),
                (4, "face"),
                (6, "wind"),
                (7, "phase"),
                (10, "line"),
                (11, "reach"),
            ):
                row[k + "_" + name] = x[offset + d]
        if active:
            previous = j
        yield row


def export_decisions(folder, packages):
    count = 0
    with (
        gzip.open(folder / "decisions.csv.gz", "wt", newline="", encoding="utf-8-sig") as stream,
        (folder / "active-events.csv").open("w", newline="", encoding="utf-8-sig") as file,
    ):
        for label, (trials, raw, sim) in packages.items():
            for true, pred in zip(trials, sim, strict=True):
                for t, r, d in [(true, raw[true["id"]], "live"), (pred, pred, "sim")]:
                    for q in decision_rows(t, r, d, label):
                        if count == 0:
                            archive = csv.DictWriter(stream, fieldnames=list(q))
                            archive.writeheader()
                            switches = csv.DictWriter(file, fieldnames=list(q))
                            switches.writeheader()
                        archive.writerow(q)
                        if q["event"] == "active":
                            switches.writerow(q)
                        count += 1
    print(count, "decisions exported")
