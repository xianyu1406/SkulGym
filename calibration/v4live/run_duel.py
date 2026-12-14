"""Online V4 closed-loop player. Ordinary control inputs only. No weights updates."""

import argparse
import gzip
import datetime
import json
import sys
from pathlib import Path
import numpy as np

from transfer import (
    HERE,
    ROOT,
    Session,
    SkulEnv,
    RunConfig,
    check_build,
    running,
    profile_hashes,
    skulgym,
    LiveWindow,
    Binding,
    buttons,
    wire,
    button_mask,
)
from combat import clean

sys.path.insert(0, str(ROOT / "calibration/v4"))
from judge import assess, blank, mask_cues, sha, read, save, CFG, OUT
from signals import visible, expand, sense_real, action, WIDTH
from seal4 import verify


def now():
    return datetime.datetime.now().astimezone().isoformat()


def update_motion(s, seq):
    for e in s["events"]:
        if e["kind"] == "start" and e["move"]:
            seq[e["src"]] = e["move"]


def frame(before, s, ids, seq, key, prev=None):
    update_motion(s, seq)
    obj = sense_real(s, ids)
    actors = []
    for k, a in enumerate(obj["objects"]):
        ident = ids[k]
        a = a or {}
        age = round((a.get("progress") or 0) * 105) if a.get("action") == "Attack" else 0
        cancel = bool(prev and prev["actors"][k]["wind"] and a.get("action", "").startswith("Hit"))
        actors.append(
            dict(
                id=ident,
                x=s["x"] + a.get("dx", 0),
                hp=a.get("hp", 0),
                dir=a.get("face", 0),
                phase=age,
                wind=0 < age <= 45,
                seq=seq.get(ident, 0),
                cancel=cancel,
                hit=0,
            )
        )
    pid = s["playerId"]
    onset = 0
    dash = False
    cast = 0
    casts = []
    contacts = []
    any_hit = False
    death = False
    pre = {}
    loss = 0
    lethal = False
    for ev in s["events"]:
        kind, src, dst = ev["kind"], ev["src"], ev["dst"]
        if kind == "death" and src == ids[0] and ev["dead"]:
            death = True
        if kind == "start" and src == pid:
            if ev["tag"] == "Dash":
                onset = 7
                dash = True
            elif ev["tag"] == "BasicAttack":
                onset = 1 if ev["clip"] == "AttackA" else 2
        if kind == "cast":
            if src == pid:
                cast = 1 if ev["clip"] == "AttackA" else 2
            else:
                casts.append((src, ev["move"]))
        code = src, dst, ev["move"], ev["shot"]
        if kind == "prehp":
            pre[code] = ev["hp"]
        if kind != "health":
            continue
        delta = max(0.0, pre.get(code, ev["hp"]) - ev["hp"])
        if dst == pid:
            contacts.append((src, ev["move"], delta, bool(ev["evading"]), bool(ev["immune"])))
            loss += delta
        if src == pid and ev["tag"] == "Basic" and delta > 0 and ev["amount"] > 0:
            any_hit = True
            if dst in ids:
                actors[ids.index(dst)]["hit"] += delta
                if dst == ids[0] and ev["hp"] <= 0:
                    lethal = True
    loss = max(loss, before["hp"] - s["hp"], s["taken"] - before["taken"], 0)
    return dict(
        cmd=key,
        x=s["x"],
        y=s["y"],
        hp=s["hp"],
        face=s["facing"],
        began=onset,
        cast=cast,
        mode=s["motionClip"] or s["actionType"],
        dash=dash,
        safe=s["evasion"],
        actors=actors,
        enemy_casts=casts,
        contacts=contacts,
        deal=actors[0]["hit"],
        any_hit=any_hit,
        loss=loss,
        kill=bool(lethal and death),
        death=death,
        lethal=lethal,
        game=s["frame"],
        unity=s["unityFrame"],
        dt=s["dt"],
        pressed=s["pressed"],
        held=s["held"],
        released=s["released"],
        player=pid,
        blocked=s["blocked"],
        wall=s["wallLeft"] or s["wallRight"],
        visible=obj,
        grounded=s["grounded"],
        footX=s["footX"],
        footY=s["footY"],
        events=s["events"],
    )


def send(sess, s, cmd):
    vector = np.asarray(buttons(cmd), dtype=np.int64)
    assert button_mask(vector) == wire(cmd)
    post = sess.call("step", mask=wire(cmd), frames=1)["state"]
    if (
        post["frame"] != s["frame"] + 1
        or post["unityFrame"] != s["unityFrame"] + 1
        or post["held"] != wire(cmd)
        or post["room"] != s["room"]
    ):
        raise ValueError("frame, input or room changed")
    return post


def trial(sess, env, spec, models, fp, timeline, meta):
    def emit(kind, d):
        row = {"kind": kind, **d}
        try:
            raw = json.dumps(row, allow_nan=False, separators=(",", ":"))
        except ValueError:
            raw = json.dumps(clean(row), allow_nan=False, separators=(",", ":"))
        fp.write(raw + "\n")

    open_spec = spec["start"]
    emit("setup", spec)
    _, info = env.reset(seed=open_spec["seed"])
    s = info["state"]
    stable = 0
    for _ in range(240):
        s = sess.call("step", mask=0, frames=1)["state"]
        stable = (
            stable + 1
            if s["grounded"]
            and not s["blocked"]
            and not s["held"]
            and abs(s["vx"]) < 0.00001
            and s["dt"] > 0.016
            else 0
        )
        if stable >= 15:
            break
    if (
        stable < 15
        or s["map"] != "05(Clone)"
        or s["chapter"] != "Chapter1"
        or s["items"]
        or s["skull"] != "Skul"
        or any(s["traits"])
        or s["difficulty"] != -1
        or s["taken"]
        or s["damage"]
    ):
        raise RuntimeError("invalid initial scene or player")
    ids0 = Binding.bind(s, "ent").ids
    if len(ids0) != 2:
        return "invalid_binding"
    sequences = {}
    update_motion(s, sequences)
    emit("spawn", dict(s=s, ids=ids0))
    for k in open_spec["keys"]:
        s = send(sess, s, k)
        update_motion(s, sequences)
        emit(
            "prep",
            dict(
                code=k,
                x=s["x"],
                hp=s["hp"],
                frame=s["frame"],
                enemies=sense_real(s, ids0)["objects"],
                events=s["events"],
            ),
        )
    ids = Binding.bind(s, "ent").ids
    if set(ids) != set(ids0) or s["taken"] or s["blocked"] or not s["grounded"] or s["hp"] < 100:
        return "invalid_binding"
    w = LiveWindow(s, Binding.bind(s, "first"))
    meta.update(
        slot=ids0.index(ids[0]),
        target=ids[0],
        second=ids[1],
        initial_hp=w.binding.get(s)[3],
        player=s["playerId"],
    )
    initial = frame(s, s, ids, sequences, 0)
    emit("initial", initial)
    timeline.append(initial)
    history = np.zeros(WIDTH, np.float32)
    name = spec["policy"]
    limit = spec["limit"]
    age = 0
    while age < limit:
        f = visible(sense_real(s, ids), w.prev, w.vx)
        obs = np.concatenate((f, history))
        if name == "no_cue":
            obs = mask_cues(obs)
        prior = w.obs()
        key, logits = action(name, obs, prior, *models)
        emit(
            "decision",
            dict(t=age, obs=obs.tolist(), legacy=prior.tolist(), code=key, logits=logits),
        )
        history = f
        for cmd in expand(key, spec["repeat"]):
            last = s
            s = send(sess, s, cmd)
            age += 1
            row = frame(last, s, ids, sequences, cmd, timeline[-1])
            timeline.append(row)
            emit("frame", row)
            w.advance(s)
            if row["death"] or row["lethal"]:
                return None if row["kill"] else "unconfirmed"
            if s["outcome"] or s["hp"] <= 0:
                return "player_dead"
            if ids[0] not in s["enemyIds"]:
                return "unconfirmed"
            if age >= limit:
                return "timeout"
        w.finish(key)


def run(folder):
    locked = verify()
    assert (
        "torch" not in sys.modules and Path(skulgym.__file__).resolve().parent == HERE / "skulgym"
    )
    sess = Session(logs=ROOT.parents[1] / "work" / "v4logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("existing game/plugin left untouched")
    if sha(HERE / "bin/SkulGym.dll") != locked["plugin"]:
        raise ValueError("unverified plugin")
    before = profile_hashes()
    models = [
        dict(np.load(p, allow_pickle=False))
        for p in (OUT / "model/actor.npz", ROOT / "reports-v3.5/training/actor.npz")
    ]
    for m in models:
        for v in m.values():
            v.flags.writeable = False
    cfg = RunConfig(start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1)
    folder.mkdir(parents=True, exist_ok=False)
    session = dict(
        schema="skul.duel.live/4",
        started=now(),
        actor=sha(OUT / "model/actor.npz"),
        freeze=sha(OUT / "freeze.json"),
        build=check_build(sess),
        saves=len(before),
        module=skulgym.__file__,
        python=sys.executable,
        trials=[],
    )
    try:
        sess.start()
        session.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if not session["isolated"] or session["version"] != "v1.09.02.3a3":
            raise RuntimeError("guard")
        env = SkulEnv(cfg, session=sess)
        for spec in read(OUT / "order.json"):
            file = folder / f"{spec['id']:03d}-{spec['policy']}-{spec['name']}.jsonl.gz"
            t = {k: v for k, v in spec.items() if k != "start"} | dict(file=file.name)
            session["trials"].append(t)
            timeline = []
            reason = None
            try:
                with gzip.open(file, "xt", encoding="utf8", compresslevel=2) as f:
                    reason = trial(sess, env, spec, models, f, timeline, t)
            except KeyboardInterrupt:
                reason = "aborted"
                raise
            except Exception as exc:
                reason = "technical"
                t["error"] = repr(exc)
                if isinstance(exc, OSError) or sess.process.poll() is not None:
                    raise
            finally:
                t["summary"] = (
                    assess(timeline[0], timeline[1:], t["exam"], reason)
                    if timeline
                    else blank(reason or "technical")
                )
                if file.exists():
                    t["sha256"] = sha(file)
                save(folder / "session.json", session)
                print(
                    spec["id"],
                    spec["name"],
                    spec["policy"],
                    t["summary"]["status"],
                    t["summary"]["frames"],
                    t.get("error", ""),
                    flush=True,
                )
            if len(session["trials"]) >= 3 and all(q.get("error") for q in session["trials"][-3:]):
                raise RuntimeError("consecutive client faults")
    finally:
        try:
            sess.close()
        finally:
            session.update(
                finished=now(),
                matched=before == profile_hashes(),
                save_unchanged=sess.save_unchanged,
                removed=not sess.bridge.exists(),
                game_exited=not running(),
                actor_after=sha(OUT / "model/actor.npz"),
            )
            save(folder / "session.json", session)
            print(
                "exit", session["matched"], session["removed"], session["game_exited"], flush=True
            )
            verify()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    run(p.parse_args().folder)
