"""Run inside calibration/v4live. Existing single-instance build and save guards."""

from common55 import *

sys.path.insert(0, str(ROOT / "calibration/v4live"))
from run_duel import (
    Session,
    RunConfig,
    SkulEnv,
    running,
    profile_hashes,
    check_build,
    send,
    clean,
    HERE,
    skulgym,
)
from capture import ASSEMBLY
import argparse


def ready(sess, env, t, emit):
    s = env.reset(seed=t["seed"])[1]["state"]
    skipped = 0
    while not natural(s):
        emit("intro", state=s)
        if skipped >= 240:
            raise RuntimeError("control unavailable")
        s = sess.call("step", mask=0, frames=1)["state"]
        skipped += 1
    initial(s)
    t.update(
        map=s["map"],
        intro=skipped,
        initial_hp=s["hp"],
        initial_count=s["enemyCount"],
        first=s["frame"],
        initial_gold=s["gold"],
    )
    emit("spawn", state=s)
    return s


def scan(sess, env, t, emit):
    s = ready(sess, env, t, emit)
    t["shape"] = len({round(q["y"] * 2) for q in entities(s)}) > 1
    return "seen"


def run(name, folder):
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != HERE / "skulgym":
        raise RuntimeError("client interpreter mismatch")

    lock = OUT / (name + "-lock.json")
    if not lock.exists():
        raise ValueError("unregistered")
    verify(read(lock)["files"])
    plan = read(OUT / (name + "-order.json"))
    source = HERE
    if name.startswith("census"):
        episode = scan
    elif read(lock)["protocol"].get("surface", False):
        from functools import partial
        from skulgym import client as live_client
        from episode55 import episode as run_episode
        from surface55 import SpatialRun

        source = ROOT / "calibration/v55surface"
        # This launcher owns one private client process. Only change the build
        # directory from which Session reads the instrumented sensor assembly.
        live_client.ROOT = source
        episode = partial(run_episode, factory=SpatialRun)
    else:
        from episode55 import episode
    sess = Session(logs=ROOT.parents[1] / "work" / "v55logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("existing client or plugin left alone")
    before = profile_hashes()
    cfg = RunConfig(start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1)
    folder.mkdir(parents=True, exist_ok=False)
    db = dict(
        started=now(),
        phase=name,
        build=check_build(sess),
        saves=len(before),
        assembly=ASSEMBLY,
        plugin=sha(source / "bin/SkulGym.dll"),
        trials=[],
    )
    if lock.exists():
        db["lock"] = sha(OUT / (name + "-lock.json"))
    if lock.exists():
        print("sealed", db["lock"], read(lock)["modes"], flush=True)
    save = lambda: atomic(folder / "session.json", db)
    save()
    try:
        sess.start()
        db.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if not db["isolated"] or db["version"] != "v1.09.02.3a3":
            raise RuntimeError("client mismatch")
        env = SkulEnv(cfg, session=sess)
        for i, q in enumerate(plan):
            path = folder / f"{i:04d}.jsonl.gz"
            t = q | dict(id=i, file=path.name)
            db["trials"].append(t)
            try:
                with gzip.open(path, "xt", compresslevel=2, encoding="utf8") as f:

                    def emit(kind, **row):
                        o = dict(kind=kind, **row)
                        try:
                            line = json.dumps(o, separators=(",", ":"), allow_nan=False)
                        except ValueError:
                            line = json.dumps(clean(o), separators=(",", ":"), allow_nan=False)
                        f.write(line + "\n")

                    t["status"] = episode(sess, env, t, emit)
            except Exception as exc:
                t.update(error=repr(exc), status="technical")
                if isinstance(exc, OSError) or sess.process.poll() is not None:
                    raise
            finally:
                if path.exists():
                    t["sha256"] = sha(path)
                save()
                print(
                    i,
                    t["seed"],
                    t.get("map"),
                    t.get("name", ""),
                    t.get("arm", ""),
                    t.get("status"),
                    t.get("endx"),
                    t.get("loss"),
                    t.get("error", ""),
                    flush=True,
                )
            if i >= 2 and all("error" in z for z in db["trials"][-3:]):
                raise RuntimeError("repeated technical failure")
    finally:
        try:
            sess.close()
        finally:
            db.update(
                finished=now(),
                matched=before == profile_hashes(),
                save_unchanged=sess.save_unchanged,
                removed=not sess.bridge.exists(),
                game_exited=not running(),
            )
            save()
            print("exit", *[db[k] for k in ("matched", "save_unchanged", "removed", "game_exited")])
            check(db)
            if lock.exists():
                verify(read(lock)["files"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name")
    a = p.parse_args()
    run(a.name, OUT / a.name)
