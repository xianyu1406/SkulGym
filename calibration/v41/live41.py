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
from common41 import CFG, OUT, OLD, ROOT, write, read, sha, keyhash
from seal41 import now, verify
from grading import grade
from judge import blank
from online41 import History, decide
from signals import expand


def episode(sess, env, spec, case, models, extra, fp, tape, t):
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
        return "invalid_binding"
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
    ids = Binding.bind(s, "ent").ids
    if set(ids) != set(spawn):
        return "invalid_binding"
    if spec["binding"] == "far":
        ids = ids[::-1]
    t.update(
        slot=spawn.index(ids[0]),
        target=ids[0],
        second=ids[1],
        player=s["playerId"],
        prefix_loss=s["taken"],
    )
    initial = frame(s, s, ids, motion, 0)
    initial.update(cd=s["dashCd"], window=history.window, uses=history.uses)
    emit("initial", initial)
    tape.append(initial)
    if s["hp"] != 100 or s["taken"] or not s["grounded"] or s["blocked"]:
        return "invalid_binding"
    window = LiveWindow(s, Binding.bind(s, "ent", targets=ids))
    clock = 0
    while clock < 360:
        x = history.observe(tape[-1]["visible"], window.vx, tape[-1]["cd"])
        code, logits = decide(spec["policy"], x, models, extra)
        emit("decision", dict(t=clock, obs=x.tolist(), logits=logits, code=code))
        history.commit(x, code)
        for key in expand(code, 4):
            pre = s
            s = send(sess, s, key)
            row = frame(pre, s, ids, motion, key, tape[-1])
            row["cd"] = s["dashCd"]
            emit("frame", row)
            tape.append(row)
            history.tick(row["dash"], s["dashReady"])
            window.advance(s)
            clock += 1
            if row["lethal"] or row["death"]:
                return None if row["kill"] else "unconfirmed"
            if s["outcome"] or s["hp"] <= 0:
                return "player_dead"
            if ids[0] not in s["enemyIds"]:
                return "unconfirmed"
            if clock == 360:
                return "timeout"
        window.finish(code)


def weights():
    models = {}
    for k in ("model", "ppo4", "agent"):
        path = OUT / "model" if k == "agent" else OLD / k
        with np.load(path / "actor.npz", allow_pickle=False) as z:
            models[k] = dict(z)
        for t in models[k].values():
            t.flags.writeable = False
    return models


def run(folder):
    spec = verify()
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != HERE / "skulgym":
        raise RuntimeError("environment mismatch")
    sess = Session(logs=ROOT.parents[1] / "work" / "v41logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("Existing game or plugin left untouched")
    before = profile_hashes()
    models = weights()
    cfg = RunConfig(start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1)
    cases = {q["name"]: q for q in read(CFG / "blind.json")}
    folder.mkdir(parents=True, exist_ok=False)
    data = dict(
        started=now(),
        actor=sha(OUT / "model/actor.npz"),
        freeze=sha(OUT / "freeze.json"),
        build=check_build(sess),
        saves=len(before),
        trials=[],
        schema="skul.duel.live/4.1",
    )
    try:
        sess.start()
        data.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if not data["isolated"] or data["version"] != "v1.09.02.3a3":
            raise RuntimeError("client mismatch")
        env = SkulEnv(cfg, session=sess)
        for q in read(OUT / "order.json"):
            file = folder / f"{q['id']:03d}-{q['policy']}-{q['name']}-{q['binding']}.jsonl.gz"
            t = q | dict(file=file.name)
            data["trials"].append(t)
            tape = []
            reason = None
            try:
                with gzip.open(file, "xt", encoding="utf8", compresslevel=2) as f:
                    reason = episode(
                        sess, env, q, cases[q["name"]], models, spec["extra"], f, tape, t
                    )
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
                t["summary"] = (
                    grade(tape[0], tape[1:], q["group"], reason)
                    if tape
                    else blank(reason or "technical")
                )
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
                actor_after=sha(OUT / "model/actor.npz"),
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
            verify()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    run(p.parse_args().folder)
