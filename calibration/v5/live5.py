"""One real game process. Use the independent v4live virtual environment."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "v4live"))
import argparse, gzip, json
import numpy as np
from run_duel import (
    Session,
    RunConfig,
    SkulEnv,
    Binding,
    LiveWindow,
    send,
    update_motion,
    frame,
    skulgym,
    HERE,
    running,
    check_build,
    profile_hashes,
    clean,
)
from shared5 import (
    OUT,
    ROOT,
    CFG,
    V41,
    read,
    write,
    sha,
    keyhash,
    act,
    actors,
    verify,
    now,
    History,
    expand,
)
from score5 import Track, score, ordered, world


def episode(sess, env, spec, case, models, fp, tape, t):
    def emit(kind, d):
        fp.write(
            json.dumps(
                clean(dict(kind=kind, **d)),
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
            + "\n"
        )

    emit("setup", spec)
    assert spec["hash"] == keyhash(case["keys"])
    _, info = env.reset(seed=spec["seed"])
    s = info["state"]
    stable = 0
    for _ in range(240):
        s = sess.call("step", mask=0, frames=1)["state"]
        ok = (
            s["grounded"]
            and not s["blocked"]
            and not s["held"]
            and abs(s["vx"]) < 1e-5
            and s["dt"] > 0.016
        )
        stable = stable + 1 if ok else 0
        if stable >= 15:
            break
    t["map"] = s["map"]
    if (
        stable < 15
        or s["map"] != "05(Clone)"
        or s["chapter"] != "Chapter1"
        or s["items"]
        or s["skull"] != "Skul"
        or any(s["traits"])
        or s["difficulty"] != -1
        or s["damage"]
        or s["taken"]
    ):
        raise RuntimeError("unexpected initial conditions")
    spawn = Binding.bind(s, "ent").ids
    if len(spawn) != 2:
        return "lost_binding"
    emit("spawn", dict(state=s, ids=spawn))
    motion = {}
    update_motion(s, motion)
    history = History()
    for key in case["keys"]:
        pre = s
        s = send(sess, s, key)
        row = frame(pre, s, spawn, motion, key)
        row["cd"] = s["dashCd"]
        history.tick(row["dash"], s["dashReady"])
        emit("prep", row)

    if set(Binding.bind(s, "ent").ids) != set(spawn):
        return "lost_binding"
    initial = frame(s, s, spawn, motion, 0)
    initial.update(cd=s["dashCd"], window=history.window, uses=history.uses, world=world(s))
    objects = initial["visible"]["objects"]
    if any(z is None for z in objects):
        return "invalid_start"
    near = min(range(2), key=lambda j: (objects[j]["dx"] ** 2 + objects[j]["dy"] ** 2, j))
    start = {"near": near, "far": 1 - near, "slot0": 0, "slot1": 1}[spec["binding"]]
    t.update(
        slot=start,
        near=near,
        ids=spawn,
        player=s["playerId"],
        prefix_loss=s["taken"],
        init_hp=s["hp"],
    )
    emit("initial", initial)
    tape.append(initial)
    if s["hp"] != 100 or s["taken"] or not s["grounded"] or s["blocked"]:
        return "invalid_start"
    tracker = Track(spawn, start)
    window = LiveWindow(s, Binding.bind(s, "ent", targets=spawn))
    clock = 0
    while clock < spec["limit"]:
        x = history.observe(ordered(tape[-1]["visible"], tracker.slot), window.vx, tape[-1]["cd"])
        code, logits = act(spec["policy"], x, models)
        emit("decision", dict(t=clock, slot=tracker.slot, obs=x.tolist(), logits=logits, code=code))
        history.commit(x, code)
        for key in expand(code, 4):
            pre = s
            s = send(sess, s, key)
            row = frame(pre, s, spawn, motion, key, tape[-1])
            row.update(cd=s["dashCd"], world=world(s))
            history.tick(row["dash"], s["dashReady"])
            issue = tracker.update(row, history)
            emit("frame", row)
            tape.append(row)
            window.advance(s)
            clock += 1
            if issue:
                return issue
            if s["hp"] <= 0:
                return "player_dead"
            if tracker.dead == 3:
                return None
            if s["outcome"]:
                return "room_changed"
            if clock == spec["limit"]:
                return "timeout"
        window.finish(code)


def run(stage, folder):
    spec = verify(stage)
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != HERE / "skulgym":
        raise RuntimeError("environment mismatch")
    sess = Session(logs=ROOT.parents[1] / "work" / "v5logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("Existing game or plugin left untouched")
    before = profile_hashes()
    models = actors(stage == "final")
    cfg = RunConfig(start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1)
    cases = {
        q["hash"]: q
        for label in ([stage, "legacy"] if stage == "first" else [stage])
        for q in read(CFG / (label + ".json"))
    }
    folder.mkdir(parents=True, exist_ok=False)
    data = dict(
        started=now(),
        candidate=spec["candidate"],
        actor=sha(V41 / "model/actor.npz"),
        freeze=sha(OUT / f"{stage}-lock.json"),
        build=check_build(sess),
        saves=len(before),
        trials=[],
        schema="skul.twin.live/5.0",
    )
    try:
        sess.start()
        data.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if not data["isolated"] or data["version"] != "v1.09.02.3a3":
            raise RuntimeError("client mismatch")
        env = SkulEnv(cfg, session=sess)
        for q in read(OUT / f"{stage}-order.json"):
            file = folder / f"{q['id']:03d}-{q['policy']}-{q['name']}-{q['binding']}.jsonl.gz"
            t = q | dict(file=file.name)
            data["trials"].append(t)
            tape = []
            reason = None
            try:
                with gzip.open(file, "xt", encoding="utf8", compresslevel=2) as f:
                    reason = episode(sess, env, q, cases[q["hash"]], models, f, tape, t)
            except KeyboardInterrupt:
                reason = "aborted"
                raise
            except Exception as exc:
                t["error"] = repr(exc)
                reason = "technical"
                if isinstance(exc, OSError) or sess.process.poll() is not None:
                    raise
            finally:
                t["reason"] = reason
                t["summary"] = score(t.get("slot", 0), tape[1:], q["limit"], q["lead"], reason)
                if file.exists():
                    t["sha256"] = sha(file)
                write(folder / "session.json", data)
                print(
                    t["id"],
                    t["name"],
                    t["binding"],
                    t["policy"],
                    t["summary"]["status"],
                    len(tape) - 1,
                    t.get("error", ""),
                    flush=True,
                )
            if len(data["trials"]) >= 3 and all(r.get("error") for r in data["trials"][-3:]):
                raise RuntimeError("client failed repeatedly")
    finally:
        try:
            sess.close()
        finally:
            data.update(
                finished=now(),
                matched=before == profile_hashes(),
                save_unchanged=sess.save_unchanged,
                removed=not sess.bridge.exists(),
                game_exited=not running(),
                candidate_after=sha(OUT / "model/actor.npz") if stage == "final" else None,
                actor_after=sha(V41 / "model/actor.npz"),
            )
            write(folder / "session.json", data)
            print(
                "exit",
                data["matched"],
                data["save_unchanged"],
                data["removed"],
                data["game_exited"],
                flush=True,
            )
            verify(stage)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=("first", "final"))
    p.add_argument("--folder", type=Path)
    a = p.parse_args()
    run(a.stage, a.folder or OUT / a.stage)
