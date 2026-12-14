"""Inspect an interval in a completed chapter archive, with no game dependencies.
Times are response frames. Controls belong to the preceding observation."""

import argparse, gzip, io, sys, json, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, digest, button
from outledger import adjusted


def segment(arc, batch, index, at, radius):
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,55}", batch) and index >= 0
    prefix = f"reports-ch1/runs/{batch}/"
    meta = arc.read(prefix + "session.json")
    lock = f"reports-ch1/registration/{batch}.json"
    q = arc.read(lock)
    assert meta["lock"] == arc.hash(lock) and len(q["plan"]) == len(meta["trials"])
    assert all(
        meta.get(k) for k in ("matched", "isolated", "removed", "game_exited", "save_unchanged")
    )
    a = meta["trials"][index]
    assert a["id"] == index and q["plan"][index]["seed"] == a["seed"]
    assert 0 <= at <= a["frames"] and 0 <= radius <= 5000
    raw = arc.raw(prefix + a["file"])
    assert digest(raw) == a["sha256"]
    last = {}
    before = None
    t = 0
    for line in gzip.GzipFile(fileobj=io.BytesIO(raw)):
        d = json.loads(line)
        if d["kind"] == "intro":
            continue
        if d["kind"] == "decision":
            last = d
            continue
        s = d.get("state")
        if d["kind"] == "spawn":
            before = s
        elif d["kind"] == "frame":
            t += 1
        else:
            continue
        if t > at + radius:
            break
        if t >= at - radius:
            wire = button(d["key"]) if t else None
            strikes, deaths, unknown = adjusted(before, s) if t else ([], [], [])
            yield dict(
                t=t,
                room=s["room"],
                chapter=s["chapter"],
                map=s["map"],
                task=last.get("task"),
                nav=last.get("nav"),
                intent=last.get("code"),
                mask=wire,
                held=s["held"],
                player=s["playerId"],
                dx=s["footX"] - before["footX"],
                hp=s["hp"],
                maxhp=s["maxHp"],
                shield=s["shield"],
                gold=s["gold"],
                items=s["items"],
                essence=s.get("essence"),
                motion=s["motionClip"],
                enemy_ids=s["enemyIds"],
                enemy_names=s["enemyNames"],
                enemy_life=s["enemies"][4::13],
                boss_counter=s["bossKills"],
                dead=sorted(deaths),
                actual_debits=strikes,
                unverified=unknown,
                contacts=d.get("ledger", {}).get("contacts", []),
                cleared=s["cleared"],
                blocked=s["blocked"],
                dialogue=s["dialogue"],
                events=s["events"],
            )
        before = s


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("--root", type=Path, default=Path.cwd())
    cli.add_argument("batch")
    cli.add_argument("index", type=int)
    cli.add_argument("frame", type=int)
    cli.add_argument("--radius", type=int, default=2)
    a = cli.parse_args()
    for row in segment(Archive(a.root), a.batch, a.index, a.frame, a.radius):
        print(json.dumps(row, ensure_ascii=False))
