"""Independent reconciliation of high choices, low commands, settlements and preparation."""

import csv, gzip, json
import numpy as np
import torch
from common511 import OUT, V51, CFG, ROOT, read, write, rows, csvout, keyhash, sha, check_session
from control511 import models as load_models, selection as decision, CODES, alternate, expand
from defence511 import adapt, add_models
from online41 import History
from score5 import callbacks, ordered
from score51 import score, next_damage
from policy51 import pair_features
from batch51 import high_actor, low_actor
from train511 import movement
from audit51 import decision_rows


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
    expected = list(range(0, len(frames), 4))
    if t["reason"] == "technical" and calls and calls[-1]["t"] == len(frames):
        # A failed acknowledgement can leave a journalled command with zero
        # completed ticks. Verify the decision, never synthesize its effect.
        assert len(frames) % 4 == 0 and not t["summary"]["kill"] and t.get("error")
        expected.append(len(frames))
    assert [c["t"] for c in calls] == expected and len(frames) <= t["limit"]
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
    models = adapt(t, nets)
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
            if k in ("values", "move_logits"):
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
                    CODES.index(c["base_code"]),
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
        if not span:
            assert t["reason"] == "technical" and start == len(frames)
            continue
        vx = (span[-1]["footX"] - old["footX"]) / sum(f["dt"] for f in span)
        old = span[-1]
    s = score(t["slot"], frames, calls, t["limit"], t["lead"], t["reason"])
    assert s == t["summary"] and abs(damage - s["loss"]) < 0.00001
    assert not s["kill"] or (not alive and frames[-1]["hp"] > 0)
    assert not s["clean"] or damage == 0
    return dict(initial=initial, frames=frames, decisions=calls, prep=prep[-32:]), check, events


def as_nets(phase):
    nets = load_models(phase)
    return add_models(nets, OUT / "model") if phase == "exam" else nets


@torch.no_grad()
def net_check(check, device, extra):
    x = torch.tensor(np.array([z[1] for z in check]), device=device)
    expected = np.array([z[2] for z in check])
    actual = low_actor(device)(x).argmax(1).cpu().numpy()
    result = dict(low=dict(n=len(expected), disagree=int((actual != expected).sum())))
    for tag in ("active", "opening", "target_ft"):
        subset = [
            v
            for v in check
            if ("active" if v[0] in ("defence", "hold_active", "key_gate") else v[0]) == tag
        ]
        if not subset:
            continue
        path = (OUT if tag == "target_ft" else V51) / "model" / (tag + ".pt")
        net = high_actor(path, device)
        high_input = torch.tensor(np.array([v[4] for v in subset]), device=device)
        values = net.scorer(high_input).squeeze(-1).cpu().numpy()
        ref = np.array([v[3] for v in subset])
        error = float(np.abs(values - ref).max())
        result[tag] = dict(
            n=len(values),
            max_error=error,
            disagree=int(((values[:, 1] > values[:, 0]) != (ref[:, 1] > ref[:, 0])).sum()),
        )
        assert error < 0.0001
    if extra:
        net = movement()
        net.load_state_dict(
            torch.load(OUT / "model/defence.pt", map_location="cpu", weights_only=True)["net"]
        )
        observed = (
            net.to(device)(
                torch.tensor(np.array([r[0] for r in extra]), dtype=torch.float32, device=device)
            )
            .cpu()
            .numpy()
        )
        ref = np.array([r[1] for r in extra])
        error = float(abs(observed - ref).max())
        result["defence"] = dict(
            n=len(extra), max_error=error, disagree=int((observed.argmax(1) != ref.argmax(1)).sum())
        )
        assert error < 0.0001
    return result


def audit(folder, phase, device):
    m = check_session(phase)
    nets = as_nets(phase)
    if phase == "exam":
        assert m["candidates"] == m["candidates_after"] == read(OUT / "exam-lock.json")["models"]
    order = read(OUT / (phase + "-order.json"))
    raw = {}
    all_calls = []
    index = []
    extra = []
    with gzip.open(folder / (phase + "-events.csv.gz"), "wt", encoding="utf8", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            "stage trial tick before after unity event source destination instance shot clip amount hp evading immune dead".split()
        )
        for t, q in zip(m["trials"], order, strict=True):
            assert all(t[k] == v for k, v in q.items())
            data, check, events = verify_episode(t, nets, phase)
            raw[t["id"]] = data
            out.writerows(events)
            all_calls += check
            index.append(
                {k: v for k, v in t.items() if k != "summary"} | dict(status=t["summary"]["status"])
            )
            if t["arm"] == "defence":
                for c in data.get("decisions", []):
                    x = np.asarray(c["obs"], np.float32)
                    extra.append((alternate(x) if c["swap"] else x, c["move_logits"]))
    result = net_check(all_calls, device, extra)
    stats = dict(
        phase=phase,
        n=len(index),
        frames=sum(len(x.get("frames", [])) for x in raw.values()),
        decisions=sum(len(x.get("decisions", [])) for x in raw.values()),
        parity=result,
        dt_flags=sum(
            abs(r["dt"] - 1 / 60) > 1e-5 for t in raw.values() for r in t.get("frames", [])
        ),
        session={k: v for k, v in m.items() if k != "trials"},
    )
    csvout(folder / (phase + "-index.csv"), index)
    write(folder / (phase + "-audit.json"), stats)
    print("verified", phase, stats["n"], stats["frames"], stats["decisions"], result, flush=True)
    return m["trials"], raw


def actor_data(r, slot):
    a = r["actors"][slot]
    return (
        a["id"],
        round(a["x"] - r["x"], 6),
        a["hp"],
        a["dir"],
        a["phase"],
        int(a["wind"]),
        a["seq"],
        int(a.get("missing", False)),
    )


def prep_and_decisions(folder, packs):
    count = 0
    timeline = []
    with gzip.open(folder / "actions.csv.gz", "wt", encoding="utf-8-sig", newline="") as file:
        for phase, (trials, raw, sim) in packs.items():
            for t, pred in zip(trials, sim, strict=True):
                r = raw[t["id"]]
                meta = dict(
                    stage=phase,
                    id=t["id"],
                    arm=t["arm"],
                    name=t["name"],
                    rep=t["rep"],
                    lead=t["lead"],
                )
                if r:
                    segment = r["prep"]
                    for j, f in enumerate([*segment, *r["frames"][:32]], 1 - len(segment)):
                        item = meta | dict(
                            physical=j,
                            aligned=j - t["lead"],
                            cmd=f["cmd"],
                            held=f["held"],
                            pressed=f["pressed"],
                            released=f["released"],
                            mode=f["mode"],
                            onset=f["began"],
                            dash=f["dash"],
                            hp=f["hp"],
                            loss=f["loss"],
                            x=f["x"],
                            dir=f["face"],
                            cd=round(f["cd"] * 42),
                            ready=f["visible"]["dash_ready"],
                            sources=[a[0] for a in f["contacts"] if a[2]],
                            cast=f["enemy_casts"],
                        )
                        for k in (0, 1):
                            item.update(
                                {
                                    f"{'AB'[k]}_{z}": v
                                    for z, v in zip(
                                        "id dx hp dir phase wind instance missing".split(),
                                        actor_data(f, k),
                                        strict=True,
                                    )
                                }
                            )
                        timeline.append(item)
                for info, obs, domain in ((t, r, "live"), (pred, pred, "sim")):
                    decisions = obs.get("decisions", [])
                    executed = [c for c in decisions if c["t"] < len(obs.get("frames", []))]
                    view = obs | dict(decisions=executed)
                    for z, d in zip(
                        decision_rows(info, view, domain, phase), executed, strict=True
                    ):
                        start = d["t"]
                        span = obs["frames"][start : start + 4]
                        initial = obs["initial"] if start == 0 else obs["frames"][start - 1]
                        code = d["code"]
                        before = round(initial["cd"] * 42)
                        dash = 6 <= code <= 8
                        onsets = [(j + 1, a["began"]) for j, a in enumerate(span) if a["began"]]
                        accepted = any(f["dash"] for f in span)
                        z.update(
                            lead=t["lead"],
                            proposed=d["proposed"],
                            veto=d["veto"],
                            before_code=d["base_code"],
                            movement_override=d.get("override", False),
                            override_eligible=d.get("eligible", False),
                            expanded=[f["cmd"] for f in span],
                            onsets=onsets,
                            cd_before=before,
                            cd_after=round(span[-1]["cd"] * 42),
                            dash_started=accepted,
                            dash_rejected=dash and not accepted,
                            cooldown_denial=dash and not accepted and before > 0,
                            attack_onset=any(f["began"] in (1, 2) for f in span),
                            shift_x=round(span[-1]["x"] - initial["x"], 6),
                            change_type="class"
                            if d["choices"][0] // 3 != d["choices"][1] // 3
                            else "direction"
                            if d["changes_key"]
                            else "same",
                        )
                        for horizon in (4, 8, 16):
                            window = obs["frames"][start : start + horizon]
                            z[f"harm{horizon}"] = sum(f["loss"] for f in window)
                            z[f"dealt{horizon}"] = sum(sum(f["dealt"]) for f in window)
                        if count == 0:
                            archive = csv.DictWriter(file, fieldnames=list(z))
                            archive.writeheader()
                        archive.writerow(z)
                        count += 1
    csvout(folder / "handoff-32.csv", timeline)
    print(count, "decisions", len(timeline), "handoff frames", flush=True)
