"""Replay the registered controller from its archived version in a fresh
interpreter. No game session, saved state, or action playback to the client.
Observation-by-observation prediction is checked *before* reading each next state.
Run the local trusted project only. Independent public audit needs no controller.
"""

import sys, json, gzip, argparse, hashlib, math, time
from pathlib import Path


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_file(root, path, h):
    p = (root / path).resolve()
    assert p.is_relative_to(root) and digest(p) == h, path


def hide(s):
    # Presentation and run-allocator fields cannot drive targeting/controls.
    # Room *changes* may be detected, so scene identity is opaque but stable.
    q = s.copy()
    for k in (
        "route",
        "exitTypes",
        "paths",
        "runningTypes",
        "stages",
        "upgrades",
        "hiddenClear",
        "hiddenDoor",
        "hiddenSeen",
        "clues",
        "tech",
    ):
        q.pop(k, None)
    q["seed"] = None
    if s["frame"] > 0:
        q["stage"] = None
        q["node"] = None
        q["path"] = None
    if s["map"] and s["room"] != 1:
        q["map"] = "Zone" + str(s["room"])
    return q


def replay(home, n, i, redacted, early=None):
    start = time.perf_counter()
    root = home.resolve()
    report = root / "reports-normal"
    reg = report / "registration" / (n + ".json")
    meta = json.loads(reg.read_text(encoding="utf8"))
    assert meta["entry"] == "entry" and meta["name"] == n
    base = report / "runs" / n
    db = json.loads((base / "session.json").read_text(encoding="utf8"))
    assert digest(reg) == db["lock"]
    ticket = db["trials"][i]
    assert ticket["status"] not in ("active", "technical") and ticket["id"] == i
    assert all(ticket[k] == v for k, v in meta["plan"][i].items())
    f = base / ticket["file"]
    assert f.parent.resolve() == base.resolve() and digest(f) == ticket["sha256"]
    for k in ("files", "dependencies"):
        for path, h in meta[k].items():
            check_file(root, path, h)
    src = (report / "versions" / n / "calibration/normal").resolve()
    assert src.is_relative_to(report)
    current = (src / "chapter.py").relative_to(root).as_posix()
    assert current in meta["files"]
    sys.path.insert(0, str(src))
    from chapter import Director

    assert Path(sys.modules["chapter"].__file__).resolve() == src / "chapter.py"
    ctl = None
    last = None
    d = None
    seq = 0
    count = 0
    stopped = None
    trailer = False
    salt = hashlib.sha256()
    policy = {k: ticket[k] for k in ("entry", "arm", "panel")}
    with gzip.open(f, "rb") as lines:
        for raw in lines:
            event = json.loads(raw)
            if event["kind"] == "spawn":
                assert ctl is None
                s = event["state"]
                ctl = Director(hide(s) if redacted else s, policy)
                continue
            if event["kind"] == "decision":
                assert d is None and event["t"] == count
                # Do not give this row to the director. It is used for comparison only.
                d = event
                continue
            assert event["kind"] == "frame" and not stopped
            new, key = ctl.select()
            if new is not None:
                assert d is not None and d["t"] == count
                for k in ("base", "code", "nav", "task", "slot"):
                    if d.get(k) != new.get(k):
                        raise AssertionError((n, i, count, k, d.get(k), new.get(k)))
                seq += 1
            else:
                assert d is None
            if event["key"] != key:
                raise AssertionError((n, i, count, "diverged", event["key"], key))
            salt.update(int(key).to_bytes(4, "little"))
            d = None
            s = event["state"]
            out, stopped = ctl.tick(key, hide(s) if redacted else s)
            count += 1
            if early and count >= early and not stopped:
                trailer = True
                break
    if not trailer:
        assert stopped == ticket["status"] and count == ticket["frames"]
    return dict(
        batch=n,
        trial=i,
        redacted=redacted,
        policy=meta["signature"],
        source=ticket["sha256"],
        checked=count,
        decisions=seq,
        entire=not trailer,
        result=stopped,
        keys=salt.hexdigest(),
        elapsed=time.perf_counter() - start,
    )


if __name__ == "__main__":
    assert __debug__
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("id", type=int)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--intact", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--save", type=Path)
    a = p.parse_args()
    result = replay(a.root, a.name, a.id, not a.intact, a.limit)
    if a.save:
        a.save.parent.mkdir(parents=True, exist_ok=True)
        with a.save.open("x", encoding="utf8") as out:
            json.dump(result, out, indent=2)
    print(json.dumps(result))
