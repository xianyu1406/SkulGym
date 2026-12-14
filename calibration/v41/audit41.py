"""Independent raw input, entity, actor and callback reconciliation."""

from common41 import OUT, CFG, read, rows, write, csvout, sha, keyhash, check_session
from grading import grade
from online41 import History, decide
from signals import expand
from seal41 import verify
from sim41 import models
from batch41 import prepare, subset, loadnet, Engine
import csv, gzip, json
import numpy as np
import torch


def verify_one(t, case, weights, extra, source="live"):
    p = OUT / source / t["file"]
    assert sha(p) == t["sha256"]
    tape = rows(p)
    meta = tape[0]
    assert all(t[k] == v for k, v in meta.items() if k != "kind")
    prep = [q for q in tape if q["kind"] == "prep"]
    if t["reason"] in ("technical", "aborted") and not any(q["kind"] == "initial" for q in tape):
        return None, []
    assert keyhash([q["cmd"] for q in prep]) == case["hash"] == t["hash"]
    spawn = next(q for q in tape if q["kind"] == "spawn")
    ids = spawn["ids"]
    assert ids[t["slot"]] == t["target"] and ids[1 - t["slot"]] == t["second"]
    start = next(q for q in tape if q["kind"] == "initial")
    frames = [q for q in tape if q["kind"] == "frame"]
    decisions = [q for q in tape if q["kind"] == "decision"]
    dist = [abs(q["x"] - start["x"]) for q in start["actors"]]
    if t["binding"] == "near":
        assert dist[0] <= dist[1] + 1e-5
    else:
        assert dist[0] >= dist[1] - 1e-5
    assert json.loads(json.dumps(grade(start, frames, t["group"], t["reason"]))) == t["summary"]
    history = History()
    for r in prep:
        history.tick(r["dash"], r["visible"]["dash_ready"])
    assert (history.window, history.uses) == (start["window"], start["uses"])
    assert [q["t"] for q in decisions] == list(range(0, len(frames), 4))
    old = start
    vx = 0
    evals = []
    for step in decisions:
        x = history.observe(old["visible"], vx, old["cd"])
        np.testing.assert_allclose(x, step["obs"], atol=1e-5)
        code, logit = decide(t["policy"], x, weights, extra)
        assert code == step["code"] and np.allclose(logit, step["logits"], atol=1e-5)
        if t["policy"] == "agent":
            evals.append((x, step["logits"]))
        history.commit(x, code)
        j = step["t"]
        part = frames[j : j + 4]
        assert [r["cmd"] for r in part] == expand(code, 4)[: len(part)]
        for r in part:
            history.tick(r["dash"], r["visible"]["dash_ready"])
        vx = (part[-1]["footX"] - old["footX"]) / sum(r["dt"] for r in part)
        old = part[-1]
    prev = start
    for j, r in enumerate(frames, 1):
        assert r["game"] == start["game"] + j and r["unity"] == start["unity"] + j
        assert r["held"] == r["cmd"] % 3 + (
            32 if 6 <= r["cmd"] <= 8 else 64 if r["cmd"] >= 9 else 0
        )
        assert [a["id"] for a in r["actors"]] == [t["target"], t["second"]]
        me = t["player"]
        pre = {}
        contacts = []
        dead = False
        lethal = False
        deal = 0
        for e in r["events"]:
            pair = (e["src"], e["dst"], e["move"], e["shot"])
            if e["kind"] == "death" and e["src"] == t["target"] and e["dead"]:
                dead = True
            if e["kind"] == "prehp":
                pre[pair] = e["hp"]
            if e["kind"] == "health" and (e["dst"] == me or e["src"] == me):
                delta = max(0, pre.pop(pair) - e["hp"])
                if e["dst"] == me:
                    contacts.append([e["src"], e["move"], delta, e["evading"], e["immune"]])
                elif e["dst"] == t["target"] and e["tag"] == "Basic" and e["amount"] > 0:
                    deal += delta
                    if delta > 0 and e["hp"] <= 0:
                        lethal = True
        assert contacts == r["contacts"] and deal == r["deal"]
        assert r["kill"] == (dead and lethal)
        assert r["loss"] >= max(0, prev["hp"] - r["hp"]) - 1e-6
        prev = r
    return dict(initial=start, frames=frames, decisions=decisions), evals


def archive_index(folder):
    index = []
    sessions = {}
    for label in ("fit", "check", "rooms", "more", "live", "legacy-live"):
        m = check_session(label)
        sessions[label] = {k: v for k, v in m.items() if k != "trials"} | dict(n=len(m["trials"]))
        if label == "legacy-live":
            assert sha(OUT / "legacy-order.json") == m["plan_sha"]
        elif label != "live":
            assert sha(CFG / (label + ".json")) == m["plan_sha"]
        for t in m["trials"]:
            index.append(
                dict(
                    source=label,
                    file=t["file"],
                    sha256=t["sha256"],
                    name=t["name"],
                    seed=t["seed"],
                    map=t.get("map"),
                    status=t.get("status") or t.get("summary", {}).get("status"),
                )
            )
    csvout(folder / "raw-index.csv", index)
    write(folder / "sessions.json", sessions)
    return sessions


def audit(folder, device="cpu"):
    spec = verify()
    manifest = read(OUT / "live/session.json")
    assert manifest["started"] > spec["locked"]
    assert manifest["actor"] == spec["actor"] == manifest["actor_after"] and manifest[
        "freeze"
    ] == sha(OUT / "freeze.json")
    archive_index(folder)
    cases = {q["name"]: q for q in read(CFG / "blind.json")}
    weights = models()
    data = {}
    calls = []
    trials = manifest["trials"]
    with gzip.open(folder / "events.csv.gz", "wt", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            "trial tick unity type source destination move shot clip hp amount evading immune death".split()
        )
        for t, q in zip(trials, read(OUT / "order.json"), strict=True):
            assert all(t[k] == v for k, v in q.items())
            r, dec = verify_one(t, cases[t["name"]], weights, spec["extra"])
            if not r:
                continue
            data[t["id"]] = r
            calls += dec
            for tick, frame in enumerate(r["frames"], 1):
                for e in frame["events"]:
                    if e["kind"] in ("start", "cast", "end", "death", "health", "prehp"):
                        writer.writerow(
                            [
                                t["id"],
                                tick,
                                *[
                                    e[k]
                                    for k in "unity kind src dst move shot clip hp amount evading immune dead".split()
                                ],
                            ]
                        )
    net = loadnet(OUT / "model/agent.pt", device)
    x = torch.as_tensor(np.array([a for a, b in calls]), device=device)
    if not spec["extra"]:
        x[:, 72:] = 0
    with torch.no_grad():
        pred = net.actor(x).cpu().numpy()
    actual = np.array([b for a, b in calls])
    parity = dict(
        n=len(calls),
        max_error=float(abs(pred - actual).max()),
        mismatch=int((pred.argmax(1) != actual.argmax(1)).sum()),
    )
    assert not parity["mismatch"] and parity["max_error"] < 0.0001
    health = dict(
        n=len(trials),
        scored_tapes=len(data),
        frames=sum(len(r["frames"]) for r in data.values()),
        decisions=sum(len(r["decisions"]) for r in data.values()),
        actor=spec["actor"],
        policy=parity,
        timing_flags=sum(
            abs(f["dt"] - 1 / 60) > 0.00001 for r in data.values() for f in r["frames"]
        ),
    )
    print("audit", health, flush=True)
    write(folder / "integrity.json", health)
    return trials, data


def inputs(folder, trials, raw, sim, device):
    # Feed identical *recorded commands*, never live positions or event timings.
    # Align the physical spawn ID even if near/far order changed during preparation.
    cases = {q["name"]: q for q in read(CFG / "blind.json")}
    selected = [t for t in trials if t["id"] in raw and raw[t["id"]]["frames"]]
    s = []
    out = []
    tracks = []
    for t in selected:
        i = t["id"]
        r = raw[i]
        pred = sim[i]
        s.append(cases[t["name"]])
        f = r["frames"]
        g = pred["frames"]
        a = [r["initial"], *f]
        b = [pred["initial"], *g]

        def first(test, pairs=tuple(zip(a, b, strict=False))):
            return next((n for n, (u, v) in enumerate(pairs) if test(u, v)), None)

        tracks.append(f)
        item = dict(
            id=i,
            name=t["name"],
            policy=t["policy"],
            binding=t["binding"],
            rep=t["rep"],
            slot_switch=t["slot"] != pred["slot"],
            initial_cd_live=round(r["initial"]["cd"] * 42),
            initial_cd_sim=round(pred["initial"]["cd"] * 42),
            first_cmd=first(lambda u, v: u.get("cmd", 0) != v.get("cmd", 0)),
            first_dx=first(lambda u, v: abs(u["x"] - v["x"]) > 0.005),
            first_wind=first(
                lambda u, v: any(
                    x["wind"] != y["wind"] for x, y in zip(u["actors"], v["actors"], strict=True)
                )
            ),
            first_face=first(
                lambda u, v: any(
                    x["dir"] != y["dir"]
                    for x, y in zip(u["actors"], v["actors"], strict=True)
                    if min(x["hp"], y["hp"]) > 0
                )
            ),
            first_hit=first(lambda u, v: bool(u.get("deal")) != bool(v.get("deal"))),
            first_hurt=first(lambda u, v: bool(u.get("loss")) != bool(v.get("loss"))),
            live_loss=t["summary"]["loss"],
            sim_loss=pred["summary"]["loss"],
            live_frames=len(f),
            sim_frames=len(g),
        )
        out.append(item)
    speed = [sim[t["id"]]["speed"] for t in selected]
    # Rebuild original sorted per-rep banks to preserve each row's initial damage RNG.
    from batch41 import paired

    protocol = read(CFG / "protocol.json")
    starts = read(CFG / "blind.json")
    layout = [
        (c["name"], j + 1, b)
        for j in range(protocol["reps"])
        for c in starts
        for b in ("near", "far")
    ]
    banks = [paired(prepare(starts, device, seed=x)) for x in protocol["sim_seeds"]]
    ix = torch.tensor(
        [layout.index((t["name"], t["rep"], t["binding"])) for t in selected], device=device
    )
    s0, w0, _ = subset(tuple(torch.cat(z) for z in zip(*banks, strict=True)), ix)
    assert w0[:, [7, 17]].tolist() == speed
    slots = torch.tensor([t["slot"] for t in selected], dtype=torch.int32, device=device)
    e = Engine(len(selected), device, repeat=1)
    e.load((s0, w0, slots))
    n = max(map(len, tracks))
    keys = torch.tensor(
        [[row["cmd"] for row in f] + [0] * (n - len(f)) for f in tracks], device=device
    ).T
    fixed = torch.cat([e.tick(k).clone() for k in keys], 1).cpu().numpy()
    with gzip.open(folder / "frames.csv.gz", "wt", encoding="utf8", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            "id tick live_cmd sim_cmd x_live x_closed x_fixed hp_live hp_closed hp_fixed target_live target_closed target_fixed loss_live loss_closed loss_fixed".split()
        )
        for item, track, log, t in zip(out, tracks, fixed, selected, strict=True):
            limit = min(len(track), int(log[:, 0].sum()))
            dx = abs(np.array([v["x"] for v in track[:limit]]) - log[:limit, 2] / 1000 + 5)
            gaps = np.flatnonzero(dx > 0.005)
            item.update(
                fixed_n=limit,
                fixed_dx=int(gaps[0]) + 1 if len(gaps) else None,
                fixed_mae=round(float(dx.mean()), 7) if limit else None,
                fixed_first_hurt=next(
                    (i + 1 for i, q in enumerate(log[:limit]) if q[19] + q[30]), None
                ),
                fixed_loss=int(log[:limit, [19, 30]].sum()),
            )
            for j, f in enumerate(track):
                g = sim[t["id"]]["frames"]
                q = g[j] if j < len(g) else {}
                a = log[j] if j < limit else None
                writer.writerow(
                    [
                        t["id"],
                        j + 1,
                        f["cmd"],
                        q.get("cmd"),
                        f["x"],
                        q.get("x"),
                        a[2] / 1000 - 5 if a is not None else None,
                        f["hp"],
                        q.get("hp"),
                        a[4] if a is not None else None,
                        f["actors"][0]["hp"],
                        q["actors"][0]["hp"] if q else None,
                        a[12 + 11 * t["slot"]] if a is not None else None,
                        f["loss"],
                        q.get("loss"),
                        a[19] + a[30] if a is not None else None,
                    ]
                )
    csvout(folder / "first-gaps.csv", out)
    return out
