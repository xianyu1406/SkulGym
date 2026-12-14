"""Execute only the registered local experiment. No duplicate client or trial reuse."""

from basech import *
import contextlib, traceback, msvcrt
from capture56 import (
    Session,
    RunConfig,
    SkulEnv,
    running,
    profile_hashes,
    check_build,
    HERE,
    skulgym,
    ASSEMBLY,
    scan,
    clean,
)
from skulgym import client as link
from finite_stream import encode, observe_clocks
from pulse_meter import Meter


class Unsafe(RuntimeError):
    pass


class Local(Session):
    def call(self, op, **args):
        if op not in ("reset", "step", "status"):
            raise Unsafe("unknown operation")
        if op == "step" and (set(args) != {"mask", "frames"} or args["frames"] != 1):
            raise Unsafe("unexpected arguments")
        if self.process is None or self.process.poll() is not None:
            raise Unsafe("client no longer owned")
        r = super().call(op, **args)
        if not r.get("isolated") or r.get("version") != "v1.09.02.3a3":
            raise Unsafe("isolation or build changed")
        if r.get("state"):
            observe_clocks(r["state"])
        return r


@contextlib.contextmanager
def exclusive():
    WORK.mkdir(exist_ok=True, parents=True)
    with (WORK / "client.lock").open("a+b") as f:
        if f.tell() == 0:
            f.write(b"1")
            f.flush()
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def run(name):
    folder = batch(name)
    lock = lockfile(name)
    q = read(lock)
    assert __debug__ and q["name"] == name
    assert Path(__file__).resolve().is_relative_to(LOG / "versions" / name)
    if "torch" in sys.modules or Path(skulgym.__file__).resolve().parent != CLIENT / "skulgym":
        raise Unsafe("interpreter mismatch")
    verify(q["files"])
    verify(q["dependencies"])
    seq = q["plan"]
    kind = q["kind"]
    if kind == "survey":
        episode = scan
        source = CLIENT
    elif kind in ("probe", "tune", "development", "confirm", "gate"):
        from instant import episode as advance
        from brain import make_runner
        from functools import partial

        source = AVATAR
        episode = partial(advance, factory=make_runner)
    elif kind in ("chapter-dev", "chapter-eval", "boss-dev"):
        from chapter import episode

        source = AVATAR
    else:
        raise ValueError(kind)
    movie = q.get("movie")
    if q.get("execution") == "headless":
        source = Path(__file__).resolve().parent / "observer"
        if movie or sha(source / "bin/SkulGym.dll") != q["observer"]:
            raise Unsafe("headless build changed")
    if movie:
        import cinema

        source = Path(__file__).resolve().parent / "camera"
        if movie["plugin"] != sha(source / "bin/SkulGym.dll"):
            raise Unsafe("Capture plugin mismatch")
    link.ROOT = source
    sess = Local(window=bool(movie), logs=WORK / "client-logs" / name)
    if running() or sess.bridge.exists():
        raise Unsafe("existing client or plugin, left intact")
    bef = profile_hashes()
    stamp = hashlib.sha256(json.dumps(bef, sort_keys=True).encode()).hexdigest()
    chk = WORK / "protected.json"
    if not chk.exists():
        seal(chk, dict(stamp=stamp, n=len(bef)))
    if stamp != read(chk)["stamp"]:
        raise Unsafe("protected profile has changed")
    cfg = RunConfig(
        start=q.get("entry", "combat"),
        difficulty="normal",
        traits="none",
        chapter=1,
        frame_skip=1,
        skip_story=q.get("skip_story", True),
    )
    folder.mkdir(parents=True, exist_ok=True)
    index = folder / "session.json"
    build = check_build(sess)
    if index.exists():
        db = read(index)
        assert (
            db["lock"] == sha(lock)
            and db["fingerprint"] == stamp
            and db["plugin"] == sha(source / "bin/SkulGym.dll")
        )
        if (
            db.get("matched") == False
            or db.get("save_unchanged") == False
            or db.get("isolated") == False
        ):
            raise Unsafe("prior protection issue")
        for i, row in enumerate(db["trials"]):
            assert i == row["id"] and all(row[k] == v for k, v in seq[i].items())
            data = folder / row["file"]
            if row.get("status") == "active":
                assert i == len(db["trials"]) - 1
                row.update(
                    status="technical",
                    error="interrupted, retained, never replayed",
                    finished=now(),
                    sha256=sha(data) if data.exists() else None,
                )
            elif row["sha256"]:
                assert data.exists() and sha(data) == row["sha256"]
        if len(db["trials"]) == len(seq) and db.get("finished"):
            check(db)
            print("Completed previously, no replay", name)
            return
    else:
        db = dict(
            started=now(),
            phase=name,
            build=build,
            saves=len(bef),
            fingerprint=stamp,
            assembly=ASSEMBLY,
            plugin=sha(source / "bin/SkulGym.dll"),
            trials=[],
            lock=sha(lock),
            launches=[],
            entry=cfg.start,
        )
    session = dict(started=now(), host=os.getpid(), log=sess.log.name, first=len(db["trials"]))
    db["launches"].append(session)
    for k in ("matched", "game_exited", "removed", "finished", "save_unchanged"):
        db.pop(k, None)

    def save(st="running"):
        atomic(index, db)
        trials = db["trials"]
        n = len(trials) - int(bool(trials) and trials[-1]["status"] == "active")
        note(
            name,
            st,
            q["reason"],
            n,
            len(seq),
            cue(name),
            lock=db["lock"],
            active=n if n < len(trials) else None,
            pending_start=len(trials),
            distribution=dict(Counter(v["status"] for v in trials)),
            pid=session.get("client"),
            host=os.getpid(),
            registry=lock.relative_to(ROOT).as_posix(),
        )

    print("START", name, kind, build, db["lock"], len(seq), flush=True)
    save()
    try:
        if movie:
            cinema.setup(name, len(db["trials"]), movie)
        sess.start()
        if movie:
            session["renderer"] = cinema.lower_game(sess.process.pid)
        db.update(version=sess.status["version"], isolated=sess.status["isolated"])
        session.update(client=sess.process.pid, isolated=db["isolated"])
        if not db["isolated"] or db["version"] != "v1.09.02.3a3":
            raise Unsafe("startup not verified")
        if bef != profile_hashes() or not sess.bridge.exists() or sha(sess.bridge) != db["plugin"]:
            raise Unsafe("initial receipt failure")
        env = SkulEnv(cfg, session=sess)
        for i in range(len(db["trials"]), len(seq)):
            if profile_hashes() != bef:
                raise Unsafe("protected save change")
            if shutil.disk_usage(folder).free < (2_600_000_000 if movie else 500_000_000):
                raise OSError("insufficient project disk space")
            path = folder / f"{i:04d}.jsonl.gz"
            if path.exists():
                raise Unsafe("would overwrite existing result")
            t = seq[i] | dict(id=i, file=path.name, started=now(), status="active")
            db["trials"].append(t)
            save()
            try:
                meter = Meter(folder, name, i) if kind in ("chapter-dev", "chapter-eval") else None
                with gzip.open(path, "xt", encoding="utf8", compresslevel=2) as fp:

                    def emit(kind, **fields):
                        row = {"kind": kind, **fields}
                        line = encode(row)
                        fp.write(line + "\n")
                        if meter is not None and not meter.warn:
                            try:
                                meter.track(kind, fields, fp)
                            except (OSError, KeyError, TypeError, ValueError, IndexError) as err:
                                meter.warn = True
                                print("Optional display paused", repr(err), flush=True)

                    t["status"] = episode(sess, env, t, emit)
            except Exception as exc:
                t.update(status="technical", error=repr(exc), trace=traceback.format_exc())
                if isinstance(exc, (Unsafe, OSError)) or sess.process.poll() is not None:
                    raise
            finally:
                t.update(finished=now(), sha256=sha(path) if path.exists() else None)
                save()
                print(
                    i,
                    t["seed"],
                    t.get("map"),
                    t["arm"],
                    t["status"],
                    t.get("frames"),
                    t.get("loss"),
                    t.get("error", ""),
                    flush=True,
                )
            if movie and t.get("frames", 0) > 260:
                check_file = LOG / "movies" / name / f"{i:04d}.frames.csv"
                if not check_file.is_file() or (check_file.parent / "errors.txt").is_file():
                    raise Unsafe("Recorder fault, preserve motion receipts and repair capture")
            if i >= 2 and all(v["status"] == "technical" for v in db["trials"][-3:]):
                raise RuntimeError("repeated technical faults")
    finally:
        try:
            sess.close()
        finally:
            session.update(
                finished=now(),
                matched=bef == profile_hashes(),
                save_unchanged=sess.save_unchanged,
                removed=not sess.bridge.exists(),
                game_exited=not running(),
                after=len(db["trials"]),
            )
            db.update(
                {
                    k: session[k]
                    for k in ("finished", "matched", "save_unchanged", "removed", "game_exited")
                }
            )
            safe = all(
                db.get(k)
                for k in ("matched", "save_unchanged", "removed", "game_exited", "isolated")
            )
            if movie:
                for row in db["trials"]:
                    if not row.get("recording"):
                        row["recording"] = cinema.track(name, row["id"], row.get("frames"))
                        print("MOVIE", row["id"], row["recording"], flush=True)
            save("closed" if safe and len(seq) == len(db["trials"]) else "interrupted")
            print("CLOSE", session, flush=True)
            check(db)
            verify(q["files"])
            verify(q["dependencies"])


if __name__ == "__main__":
    with exclusive():
        run(sys.argv[1])
