"""Independent replay of recorded observations, ID joins and outcomes. No client required."""

import csv
import gzip
import json

import numpy as np
from analyze import extract, source
from design import CFG, OUT, write
from evaluate import OLD
from judge import assess, mask_cues, read
from seal4 import sha, verify
from signals import WIDTH, action, expand, visible

from skulgym.first_hit.interface import ACTIONS


def csvsave(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_episode(row, folder=OUT / "live"):
    path = folder / row["file"]
    if sha(path) != row["sha256"]:
        raise ValueError(path)
    with gzip.open(path, "rt", encoding="utf8") as fp:
        data = [json.loads(x) for x in fp]
    initial = next((x for x in data if x["kind"] == "initial"), None)
    return (
        initial,
        [x for x in data if x["kind"] == "frame"],
        [x for x in data if x["kind"] == "decision"],
        data,
    )


def audit_trial(row, weights, first):
    initial, frames, decisions, data = load_episode(row)
    if initial is None:
        return [], [], [], {}

    def ref(x):
        return json.loads(json.dumps(x))

    actual = row["summary"]
    computed = assess(
        initial,
        frames,
        row["exam"],
        actual["status"]
        if actual["status"]
        in ("invalid_binding", "technical", "unconfirmed", "aborted", "timeout", "player_dead")
        else None,
    )
    if ref(computed) != actual:
        raise ValueError(("outcome mismatch", row["id"]))
    assert initial["actors"][0]["id"] == row["target"]
    spec = data[0]
    assert spec["kind"] == "setup"
    assert [q["code"] for q in data if q["kind"] == "prep"] == spec["start"]["keys"]
    assert [q["t"] for q in decisions] == list(range(0, len(frames), row["repeat"]))
    target = row["target"]
    last = -1
    old = initial
    vx = 0
    hist = np.zeros(WIDTH, np.float32)
    actor_calls = []
    partial = []
    trace = []
    for dec in decisions:
        i = dec["t"]
        assert i % row["repeat"] == 0
        obs = visible(old["visible"], last, vx)
        obs2 = np.concatenate([obs, hist])
        if row["policy"] == "no_cue":
            obs2 = mask_cues(obs2)
        np.testing.assert_allclose(obs2, dec["obs"], atol=1e-5)
        obj = old["visible"]["objects"][0]
        assert obj
        ref_legacy = np.asarray(
            [
                obj["dx"] / 4,
                abs(obj["dx"]) / 4,
                obj["dy"] / 2,
                1,
                vx / 5,
                i > 0,
                old["face"],
                old["grounded"],
                *(last == a for a in ACTIONS),
            ],
            np.float32,
        )
        np.testing.assert_allclose(ref_legacy, dec["legacy"], atol=1e-5)
        key, logits = action(
            row["policy"], obs2, np.asarray(dec["legacy"], np.float32), weights, first
        )
        assert key == dec["code"] and np.allclose(logits, dec["logits"], atol=2e-5)
        if row["policy"] in ("ppo", "no_dash", "no_cue"):
            actor_calls.append((obs2, logits))
        stop = min(len(frames), i + row["repeat"])
        span = frames[i:stop]
        assert [f["cmd"] for f in span] == expand(key, row["repeat"])[: len(span)]
        dt = sum(v["dt"] for v in span)
        vx = (span[-1]["footX"] - old["footX"]) / dt if dt > 0 else 0.0
        old = span[-1]
        last = key
        hist = obs
    hp = initial["hp"]
    me = initial["player"]
    loss = 0
    for i, f in enumerate(frames, 1):
        assert f["game"] == initial["game"] + i and f["unity"] == initial["unity"] + i
        assert f["actors"][0]["id"] == target and f["actors"][1]["id"] == row["second"]
        assert f["held"] == (
            f["cmd"] % 3 + (32 if 6 <= f["cmd"] <= 8 else 64 if f["cmd"] >= 9 else 0)
        )
        assert f["loss"] >= max(0, hp - f["hp"]) - 1e-6
        # Rebuild each actor's settlement from paired callbacks, even when HP is unchanged.
        before = {}
        contacts = []
        target_damage = 0
        for ev in f["events"]:
            key = (ev["src"], ev["dst"], ev["move"], ev["shot"])
            if ev["kind"] == "prehp":
                before[key] = ev["hp"]
            if ev["kind"] == "health" and (
                ev["dst"] == me or (ev["src"] == me and ev["dst"] == target)
            ):
                delta = max(0, before.pop(key) - ev["hp"])
                if ev["dst"] == me:
                    contacts.append(
                        [ev["src"], ev["move"], delta, bool(ev["evading"]), bool(ev["immune"])]
                    )
                elif ev["tag"] == "Basic" and ev["amount"] > 0:
                    target_damage += delta
        assert contacts == f["contacts"] and abs(f["deal"] - target_damage) < 1e-6
        hp = f["hp"]
        loss += f["loss"]
        if f["kill"]:
            assert any(
                e["kind"] == "death" and e["src"] == target and e["dead"] for e in f["events"]
            )
            assert any(
                e["kind"] == "health"
                and e["src"] == me
                and e["dst"] == target
                and e["hp"] <= 0
                and e["amount"] > 0
                for e in f["events"]
            )
        if f["wall"] or f["blocked"] or abs(f["dt"] - 1 / 60) > 0.00001:
            partial.append((i, f["wall"], f["blocked"], f["dt"]))
        for ev in f["events"]:
            if ev["kind"] in ("health", "death", "start", "cast", "end"):
                trace.append(
                    [
                        row["id"],
                        i,
                        ev["unity"],
                        ev["kind"],
                        ev["src"],
                        ev["dst"],
                        ev["move"],
                        ev["clip"],
                        ev["dir"],
                        ev["amount"],
                        ev["hp"],
                        ev["evading"],
                        ev["immune"],
                        ev["dead"],
                    ]
                )
    assert abs(loss - actual["loss"]) < 1e-5
    assert not actual["clean"] or (actual["kill"] and loss == 0)
    assert not actual["full"] or (
        actual["active_evade"] and actual["clean_counter"] and actual["attacked"]
    )
    return actor_calls, partial, trace, dict(initial=initial, frames=frames, decisions=decisions)


def live(out, device="cpu"):
    import torch
    from train import Generation2

    spec = verify()
    run = read(OUT / "live/session.json")
    assert all(run[x] for x in ("matched", "save_unchanged", "game_exited", "removed", "isolated"))
    assert spec["locked"] < run["started"]
    assert run["actor"] == run["actor_after"] == spec["actor"]
    assert run["freeze"] == sha(OUT / "freeze.json")
    trials = run["trials"]
    weights = dict(np.load(OUT / "model/actor.npz"))
    first = dict(np.load(OLD))
    index = []
    calls = []
    issues = {}
    raw = {}
    dest = out / "events.csv.gz"
    with gzip.open(dest, "wt", newline="", encoding="utf8") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            [
                "trial",
                "tick",
                "unity",
                "event",
                "source",
                "target",
                "instance",
                "clip",
                "facing",
                "settled",
                "remaining",
                "evading",
                "immune",
                "dead",
            ]
        )
        for row, assignment in zip(trials, read(OUT / "order.json"), strict=True):
            assert all(row[k] == v for k, v in assignment.items() if k != "start")
            with gzip.open(OUT / "live" / row["file"], "rt", encoding="utf8") as tape_file:
                assert json.loads(tape_file.readline()) == dict(kind="setup", **assignment)
            a, interference, trace, tape = audit_trial(row, weights, first)
            calls.extend(a)
            writer.writerows(trace)
            if interference:
                issues[row["id"]] = interference
            if tape:
                raw[row["id"]] = tape
            index.append(
                {k: v for k, v in row.items() if k not in ("summary", "error")}
                | dict(status=row["summary"]["status"], error=row.get("error", ""))
            )
    net = Generation2().to(device)
    net.load_state_dict(
        torch.load(OUT / "model/agent.pt", map_location=device, weights_only=True)["net"]
    )
    with torch.no_grad():
        logits = (
            net.actor(torch.as_tensor(np.array([a for a, b in calls]), device=device)).cpu().numpy()
        )
    got = np.array([b for a, b in calls])
    parity = dict(
        n=len(calls),
        max_abs_error=float(abs(logits - got).max()),
        disagreements=int((logits.argmax(1) != got.argmax(1)).sum()),
    )
    csvsave(out / "index.csv", index)
    write(
        out / "integrity.json",
        dict(
            n=len(trials),
            actor=spec["actor"],
            policy=parity,
            flags=issues,
            protocol=run["schema"],
            exit=run["finished"],
        ),
    )
    return trials, raw


def controls(out):
    rows = []
    for meta, case, d in source("controls"):
        ev, _, _ = extract(d)
        n = case["prefix"]
        casts = [i - n for i, slot in ev["cast"] if i > n]
        harm = [i - n for i, slot in ev["hurt"] if i > n]
        rows.append(
            dict(
                name=meta["name"],
                rep=meta["rep"],
                file=meta["file"],
                cast=casts,
                harm=harm,
                sha256=meta["sha256"],
            )
        )
    write(out / "controls.json", rows)
    return rows


def integrity(out):
    sessions = {}
    idx = []
    for label in ("seeds", "controls", "probe", "check", "confirm", "live", "edges", "stride"):
        m = read(OUT / label / "session.json")
        if label != "live":
            assert m["plan_sha"] == sha(CFG / (label + ".json"))
            assert m["bridge"] == read(OUT / "freeze.json")["plugin"]
        for f in ("isolated", "game_exited", "matched", "save_unchanged", "removed"):
            assert m[f]
        sessions[label] = {k: v for k, v in m.items() if k != "trials"} | dict(n=len(m["trials"]))
        for t in m["trials"]:
            assert sha(OUT / label / t["file"]) == t["sha256"]
            idx.append(
                dict(
                    source=label,
                    file=t["file"],
                    sha256=t["sha256"],
                    status=t.get("status") or t.get("summary", {}).get("status"),
                )
            )
    write(out / "sessions.json", sessions)
    csvsave(out / "raw-index.csv", idx)
    return sessions
