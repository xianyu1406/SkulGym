"""New pressure starts. Reuse the exact first-session input and actuation loop."""

import argparse, gzip, sys
from pathlib import Path
from live51 import (
    ROOT,
    OUT,
    CFG,
    LOW,
    write,
    read,
    sha,
    now,
    verify,
    Session,
    SkulEnv,
    skulgym,
    HERE,
    profile_hashes,
    running,
    check_build,
    RunConfig,
    policies,
    episode,
    score,
)
from common51 import validate


def check():
    verify()
    lock = read(OUT / "pressure-lock.json")
    validate(lock["files"])
    return lock


def variant(models, arm):
    if arm == "hold_active":
        return models | dict(opening=models["active"])
    if arm == "cost_active":
        return models | dict(margin=0.35)
    return models


def run(folder):
    spec = check()
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != HERE / "skulgym":
        raise RuntimeError("environment mismatch")
    sess = Session(logs=ROOT.parents[1] / "work" / "v51logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("Existing game or plugin left untouched")
    before = profile_hashes()
    models = policies()
    for name in ("low", "opening", "active"):
        for w in models[name].values():
            w.flags.writeable = False
    cfg = RunConfig(start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1)
    cases = {q["hash"]: q for q in read(OUT / "pressure-programs.json")}
    folder.mkdir(parents=True, exist_ok=False)
    data = dict(
        started=now(),
        selectors=spec["selectors"],
        actor=sha(LOW),
        freeze=sha(OUT / "pressure-lock.json"),
        build=check_build(sess),
        saves=len(before),
        trials=[],
        schema="skul.priority.live/5.1",
    )
    try:
        sess.start()
        data.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if not data["isolated"] or data["version"] != "v1.09.02.3a3":
            raise RuntimeError("client mismatch")
        env = SkulEnv(cfg, session=sess)
        for q in read(OUT / "pressure-order.json"):
            file = folder / f"{q['id']:03d}-{q['policy']}-{q['name']}-{q['cohort']}.jsonl.gz"
            t = q | dict(file=file.name)
            data["trials"].append(t)
            tape = []
            calls = []
            reason = None
            try:
                with gzip.open(file, "xt", encoding="utf8", compresslevel=2) as f:
                    reason = episode(
                        sess, env, q, cases[q["hash"]], variant(models, q["arm"]), f, tape, t, calls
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
                    n: sha(OUT / "model" / (n + ".npz")) for n in ("active", "opening")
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
            check()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, default=OUT / "pressure")
    run(p.parse_args().folder)
