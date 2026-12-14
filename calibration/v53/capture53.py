"""Run inside calibration/v4live. Existing single-instance build and save guards."""

from common53 import *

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


def ready(sess, env, seed):
    _, info = env.reset(seed=seed)
    s = info["state"]
    good = 0
    for _ in range(240):
        s = sess.call("step", mask=0, frames=1)["state"]
        good = (
            good + 1
            if s["grounded"]
            and not s["blocked"]
            and not s["held"]
            and abs(s["vx"]) < 1e-5
            and s["dt"] > 0.016
            else 0
        )
        if good >= 15:
            break
    if (
        good < 15
        or s["chapter"] != "Chapter1"
        or s["items"]
        or s["skull"] != "Skul"
        or any(s["traits"])
        or s["difficulty"] != -1
        or s["damage"]
        or s["taken"]
        or s["hp"] != 100
    ):
        raise RuntimeError("initial conditions")
    return s


def run(name, folder):
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != HERE / "skulgym":
        raise RuntimeError("client interpreter mismatch")
    if name == "screen":
        from schedule53 import screen

        plan = read(OUT / "screen-order.json")
        episode = screen
    else:
        from online53 import assemble

        plan, episode = assemble(name)
    sess = Session(logs=ROOT.parents[1] / "work" / "v53logs")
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
        plugin=sha(HERE / "bin/SkulGym.dll"),
        trials=[],
    )
    if name in ("exam", "follow", "supplement", "timing"):
        db["lock"] = sha(OUT / (name + "-lock.json"))
    save = lambda: write(folder / "session.json", db)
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
            if name in ("exam", "follow", "supplement", "timing"):
                from online53 import confirm

                confirm(name)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("--folder", type=Path)
    a = p.parse_args()
    run(a.name, a.folder or OUT / a.name)
