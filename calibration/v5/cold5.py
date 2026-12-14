"""Matched cold replication on published openings. Reuse the frozen live step function without modification."""

from live5 import (
    episode,
    ROOT,
    OUT,
    CFG,
    V41,
    read,
    verify,
    sha,
    write,
    now,
    HERE,
    skulgym,
    profile_hashes,
    Session,
    RunConfig,
    SkulEnv,
    check_build,
    running,
    actors,
    score,
)
import sys, random, gzip
from pathlib import Path


def register():
    verify("final")
    if (OUT / "cold-lock.json").exists():
        raise FileExistsError("already allocated")
    tests = []
    rng = random.Random(9531112)
    for rep in (1, 2):
        block = []
        for q in read(OUT / "first-order.json"):
            if q["split"] != "legacy" or q["rep"] != rep:
                continue
            for agent in ("candidate", "guard"):
                block.append(q | dict(policy=agent, reference=q["id"]))
        rng.shuffle(block)
        tests.extend(block)
    tickets = [q | dict(id=i) for i, q in enumerate(tests)]
    path = OUT / "cold-order.json"
    write(path, tickets)
    lock = verify("final")
    files = dict(lock["files"])
    for file in (Path(__file__).resolve(), path, OUT / "first-order.json", OUT / "final-lock.json"):
        files[file.relative_to(ROOT).as_posix()] = sha(file)
    write(
        OUT / "cold-lock.json",
        lock
        | dict(
            files=files,
            n=len(tickets),
            stage="cold",
            locked=now(),
            note="Previously opened cold regressions. Frozen candidate and rule only. Compare to the original lead matched trials. No new training.",
        ),
    )
    print(len(tickets), verify("cold")["locked"])


def run(stage, folder):
    spec = verify(stage)
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != HERE / "skulgym":
        raise RuntimeError("environment mismatch")
    sess = Session(logs=ROOT.parents[1] / "work" / "v5logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("Existing game or plugin left untouched")
    before = profile_hashes()
    models = actors(stage == "cold")
    cfg = RunConfig(start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1)
    cases = {q["hash"]: q for label in ["legacy"] for q in read(CFG / (label + ".json"))}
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
                candidate_after=sha(OUT / "model/actor.npz") if stage == "cold" else None,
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
    if sys.argv[1] == "register":
        register()
    else:
        run("cold", Path(sys.argv[1]))
