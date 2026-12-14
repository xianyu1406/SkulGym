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
from common511 import ROOT, OUT, CFG, LOW, V51, read, write, sha, now, verify, keyhash
from control511 import selection as decision, models as load_models, alternate, expand
from online41 import History
from score5 import ordered, Track, world
from score51 import score


def episode(sess, env, spec, case, models, fp, tape, t, calls):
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

    # Only the original two spawn IDs can participate. A newly arrived Ent cannot
    # replace one of them, even if it sorts before both by current distance.
    if not set(spawn).issubset(s["enemyIds"]):
        return "lost_binding"
    initial = frame(s, s, spawn, motion, 0)
    initial.update(cd=s["dashCd"], window=history.window, uses=history.uses, world=world(s))
    objects = initial["visible"]["objects"]
    if any(z is None for z in objects):
        return "invalid_start"
    near = min(range(2), key=lambda j: (objects[j]["dx"] ** 2 + objects[j]["dy"] ** 2, j))
    start = near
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
    age = 0
    while clock < spec["limit"]:
        x = history.observe(ordered(tape[-1]["visible"], tracker.slot), window.vx, tape[-1]["cd"])
        before = tracker.slot
        choice = decision(x, spec["policy"], models, clock == 0, age)
        if choice["swap"]:
            tracker.slot = 1 - before
        active = bool(clock and choice["swap"])
        selected = tracker.slot
        if not clock:
            t["slot"] = selected
        y = alternate(x) if choice["swap"] else x
        code = choice["code"]
        call = dict(
            t=clock,
            prior=before,
            selected=selected,
            active=active,
            age=age,
            candidates=[spawn[before], spawn[1 - before]],
            chosen_id=spawn[selected],
            obs=x.tolist(),
            **choice,
        )
        emit("decision", call)
        calls.append(call)
        history.commit(y, code)
        age = 1 if active else min(4, age + 1)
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
            if spec["policy"] == "idle" and row["loss"]:
                return "exposed"
            if clock == spec["limit"]:
                return "timeout"
        window.finish(code)


def run(phase, folder):
    spec = verify(phase)
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != HERE / "skulgym":
        raise RuntimeError("environment mismatch")
    sess = Session(logs=ROOT.parents[1] / "work" / "v511logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("Existing game or plugin left untouched")
    before = profile_hashes()
    models = load_models(phase)
    for name in ("low", "opening", "active"):
        for w in models[name].values():
            w.flags.writeable = False
    cfg = RunConfig(start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1)
    cases = {q["hash"]: q for q in read(CFG / (phase + ".json"))}
    folder.mkdir(parents=True, exist_ok=False)
    data = dict(
        started=now(),
        selectors=spec["selectors"],
        actor=sha(LOW),
        freeze=sha(OUT / (phase + "-lock.json")),
        build=check_build(sess),
        saves=len(before),
        trials=[],
        schema="skul.priority.live/5.1.1",
    )
    try:
        sess.start()
        data.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if not data["isolated"] or data["version"] != "v1.09.02.3a3":
            raise RuntimeError("client mismatch")
        env = SkulEnv(cfg, session=sess)
        for q in read(OUT / (phase + "-order.json")):
            file = folder / f"{q['id']:03d}-{q['policy']}-{q['name']}-{q['cohort']}.jsonl.gz"
            t = q | dict(file=file.name)
            data["trials"].append(t)
            tape = []
            calls = []
            reason = None
            try:
                with gzip.open(file, "xt", encoding="utf8", compresslevel=2) as f:
                    reason = episode(sess, env, q, cases[q["hash"]], models, f, tape, t, calls)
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
                t["summary"] = score(
                    t.get("slot", 0), tape[1:], calls, q["limit"], q["lead"], reason
                )
                if file.exists():
                    t["sha256"] = sha(file)
                write(folder / "session.json", data)
                print(
                    t["id"],
                    t["name"],
                    t["cohort"],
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
                selectors_after={
                    n: sha(V51 / "model" / (n + ".npz")) for n in ("active", "opening")
                },
                actor_after=sha(LOW),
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
            verify(phase)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=("timing", "exam"))
    p.add_argument("--folder", type=Path)
    args = p.parse_args()
    run(args.phase, args.folder or OUT / args.phase)
