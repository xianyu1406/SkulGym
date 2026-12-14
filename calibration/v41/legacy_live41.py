"""Preassigned replication on the 42 published V4 openings. Never pool with the new holdout."""

import sys, gzip
from pathlib import Path
import live41 as live
from common41 import OUT, OLD, read, write, sha, keyhash
from seal41 import verify, now


def plan():
    tickets = []
    for r in read(OLD / "order.json"):
        if r["policy"] != "ppo":
            continue
        q = r["start"]
        tickets.append(
            dict(
                id=len(tickets),
                name=q["name"],
                rep=r["rep"],
                seed=q["seed"],
                binding="near",
                group=r["exam"],
                policy="agent",
                hash=keyhash(q["keys"]),
                baseline=r["id"],
            )
        )
    return tickets


def run(folder):
    spec = verify()
    assert (
        "torch" not in sys.modules
        and Path(live.skulgym.__file__).resolve().parent == live.HERE / "skulgym"
    )
    sess = live.Session(logs=live.ROOT.parents[1] / "work" / "v41logs")
    if live.running() or sess.bridge.exists():
        raise RuntimeError("Existing client left alone")
    before = live.profile_hashes()
    models = live.weights()
    cfg = live.RunConfig(
        start="combat", difficulty="normal", traits="none", chapter=1, frame_skip=1
    )
    cases = {r["name"]: r["start"] for r in read(OLD / "order.json")}
    folder.mkdir(parents=True, exist_ok=False)
    ref = OUT / "legacy-order.json"
    assert read(ref)["order"] == plan() and read(ref)["runner"] == sha(Path(__file__))
    data = dict(
        started=now(),
        actor=sha(OUT / "model/actor.npz"),
        freeze=sha(OUT / "freeze.json"),
        plan_sha=sha(ref),
        build=live.check_build(sess),
        saves=len(before),
        trials=[],
        schema="skul.duel.legacy/4.1",
    )
    try:
        sess.start()
        data.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if not data["isolated"] or data["version"] != "v1.09.02.3a3":
            raise RuntimeError("client mismatch")
        env = live.SkulEnv(cfg, session=sess)
        for q in plan():
            file = folder / f"{q['id']:03d}-{q['name']}.jsonl.gz"
            t = q | dict(file=file.name)
            data["trials"].append(t)
            tape = []
            reason = None
            try:
                with gzip.open(file, "xt", encoding="utf8", compresslevel=2) as f:
                    reason = live.episode(
                        sess, env, q, cases[q["name"]], models, spec["extra"], f, tape, t
                    )
            except Exception as exc:
                t["error"] = repr(exc)
                reason = "technical"
                if isinstance(exc, OSError) or sess.process.poll() is not None:
                    raise
            finally:
                t["reason"] = reason
                t["summary"] = (
                    live.grade(tape[0], tape[1:], q["group"], reason)
                    if tape
                    else live.blank(reason or "technical")
                )
                if file.exists():
                    t["sha256"] = sha(file)
                write(folder / "session.json", data)
                print(
                    t["id"],
                    t["name"],
                    t["summary"]["status"],
                    len(tape) - 1,
                    t.get("error", ""),
                    flush=True,
                )
            if len(data["trials"]) >= 3 and all(r.get("error") for r in data["trials"][-3:]):
                raise RuntimeError("client faults")
    finally:
        try:
            sess.close()
        finally:
            data.update(
                finished=now(),
                matched=before == live.profile_hashes(),
                save_unchanged=sess.save_unchanged,
                removed=not sess.bridge.exists(),
                game_exited=not live.running(),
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
    if sys.argv[1] == "plan":
        p = OUT / "legacy-order.json"
        if p.exists():
            raise FileExistsError(p)
        write(p, dict(time=now(), runner=sha(Path(__file__)), order=plan()))
    else:
        run(Path(sys.argv[1]))
