"""SkulGym chapter audit, standard library only. Reads raw logs; no controller imports.
Run python -ISB calibration/ch1/independent.py --root . --runs gate01
"""

import argparse, csv, gzip, hashlib, io, json, math, sys, zipfile
from pathlib import Path
from collections import defaultdict, Counter, deque


class Archive:
    def __init__(self, p):
        self.path = Path(p).resolve()
        self.z = None
        if self.path.is_file():
            self.z = zipfile.ZipFile(p)
            names = [x for x in self.z.namelist() if x.endswith("reports-ch1/TASK.md")]
            if len(names) != 1:
                raise ValueError("Ambiguous archive structure")
            self.prefix = names[0][: -len("reports-ch1/TASK.md")]

    def raw(self, s):
        if self.z:
            return self.z.read(self.prefix + s)
        return (self.path / s).read_bytes()

    def exists(self, s):
        return (self.prefix + s) in self.z.NameToInfo if self.z else (self.path / s).is_file()

    def read(self, s):
        return json.loads(self.raw(s))

    def csv(self, s):
        return list(csv.DictReader(io.StringIO(self.raw(s).decode("utf-8-sig"))))

    def hash(self, s):
        return digest(self.raw(s))


def digest(b):
    return hashlib.sha256(b).hexdigest()


def check_close(a, b):
    assert math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=0.0001), (a, b)


def button(code):
    if 0 <= code < 18:
        return code % 3 | (0, 16, 32, 64, 128, 256)[code // 3]
    if code in (96, 97, 98):
        return {96: 24, 97: 8, 98: 2048}[code]
    if 10000 <= code < 10000 + (1 << 18):
        return code - 10000
    raise ValueError(code)


def health(old, new):
    record = [old["hp"]]
    waiting = defaultdict(deque)
    absorbed = 0.0
    owner = old["playerId"]
    impacts = []
    dead = False
    hits = []
    kills = set()
    for a in new["events"]:
        if a["kind"] == "death" and a.get("dead"):
            kills.add(a["src"])
            continue
        if a["kind"] not in ("prehp", "health"):
            continue
        tag = (a["src"], a["dst"], a["shot"], a["move"])
        if a["dst"] == owner:
            record.append(a["hp"])
        if a["kind"] == "prehp":
            waiting[tag].append(a)
        elif waiting[tag]:
            before = waiting[tag].popleft()
            loss = max(0, before["hp"] - a["hp"])
            if a["dst"] == owner:
                absorbed += max(0, before["shield"] - a["shield"])
                if loss:
                    impacts.append((a["src"], loss))
                    dead |= bool(a["dead"] and a["hp"] == 0)
            if loss and a["src"] == owner and a["amount"] > 0:
                hits.append((a["dst"], loss, a["hp"] == 0))
        elif a["dst"] == owner:
            raise AssertionError("missing pre-health event")
    assert not any(k[1] == owner and len(v) for k, v in waiting.items())
    assert old["playerId"] == new["playerId"]
    record.append(new["hp"])
    change = [right - left for left, right in zip(record, record[1:])]
    lost = -sum(x for x in change if x < 0)
    restored = sum(x for x in change if x > 0)
    diff = new["taken"] - old["taken"] - absorbed - lost
    extra = max(0, diff) if dead else 0.0
    return (
        dict(
            loss=lost, heal=restored, shield=absorbed, overflow=extra, unresolved=abs(diff - extra)
        ),
        impacts,
        hits,
        sorted({i for i, _, lethal in hits if lethal and i in kills}),
    )


def objects(s):
    for j, key in enumerate(s["objectNames"]):
        dx, dy, valid, active, popup, door = s["objects"][j * 6 : j * 6 + 6]
        if active and valid:
            yield key, bool(popup), bool(door)


def live(s):
    return bool(s["map"] and s["hp"] > 0 and not s["blocked"] and s["dt"] > 0)


def origin(s, task):
    assert live(s) and s["chapter"] == "Chapter1" and s["seed"] == task["seed"]
    assert s["skull"] == "Skul" and s["difficulty"] == -1 and not s["rookie"]
    assert not any(s["traits"]) and len(s["traits"]) == 12
    assert s["hp"] == 100 and not s["items"] and not s["damage"] and not s["taken"]


def game(raw, task):
    levels = 1
    scene = None
    tick = actions = 0
    player = None
    command = None
    pending = None
    proofs = []
    holding = None
    restoring = 0
    response = False
    balance = Counter()
    contacts = set()
    actors = set()
    segments = set()
    cleared = False
    valid_gate = False
    claimed = False
    initial = None
    interactions = 0
    all_names = set()
    death = False
    ignored = 0
    start = None
    observed = 0
    for row in map(json.loads, gzip.GzipFile(fileobj=io.BytesIO(raw))):
        ty = row["kind"]
        if ty == "intro":
            assert scene is None and not live(row["state"])
            continue
        if ty == "spawn":
            assert scene is None
            scene = row["state"]
            origin(scene, task)
            start = scene["map"]
            assert task["expected"] == task["map"] == start
            initial = scene["room"]
            player = scene["playerId"]
            continue
        if ty == "decision":
            assert row["t"] == tick and not death
            command = row
            actions += 1
            continue
        assert ty == "frame" and command is not None and not death
        before = scene
        scene = row["state"]
        assert row["level"] == levels
        assert scene["frame"] == tick + 1 + task["first"]
        if not row["transition"]:
            assert scene["room"] == before["room"] and scene["map"] == before["map"]
            assert scene["unityFrame"] == before["unityFrame"] + 1
            if not scene["blocked"]:
                assert scene["held"] == button(row["key"])
        if scene["skill1"] and scene.get("skull"):
            assert scene["skull"] == "Skul"
        assert not scene.get("nextSkull")
        assert scene["chapter"] in ("Chapter1", "")
        assert scene["playerId"] == player
        prior_key = command["code"]
        if command["t"] == tick:
            assert row["key"] == prior_key
        elif tick - command["t"] < 4:
            follow = (
                prior_key % 3
                if prior_key < 6 or 9 <= prior_key <= 11
                else 97
                if prior_key in (96, 97)
                else 0
            )
            assert follow == row["key"]
        else:
            raise AssertionError("decision coverage")
        # Determine wave state from actor receipts, including post-reward fixtures.
        names = before["enemyNames"]
        all_names.update(names)
        actors.update(before["enemyIds"])
        available = list(objects(before))
        on = any(q[2] for q in available)
        fixtures = (
            claimed
            and on
            and cleared
            and before["cleared"]
            and all(
                n == "Unspecified" and before["enemies"][k * 13 + 4] >= 2999
                for k, n in enumerate(names)
            )
        )
        if not before["cleared"] or before["enemyCount"] and not fixtures:
            cleared = False
        elif before["enemyCount"] == 0:
            cleared = True
        if row["key"] == 98:
            interactions += 1
            if command["task"] == "reward" and scene["held"] == 2048:
                claimed = True
            if command["task"] == "exit":
                valid_gate = bool(
                    cleared
                    and before["cleared"]
                    and any(a and b for _, a, b in available)
                    and scene["held"] == 2048
                    and tick - (proofs[-1]["entry"] if proofs else 0) < 3800
                )
                if valid_gate:
                    pending = (tick, before)
        move, impacts, hits, kills = health(before, scene)
        for k, v in move.items():
            if k not in ("unresolved",):
                check_close(v, row["ledger"]["damage" if k == "loss" else k])
            balance[k] += v
        check_close(row["loss"], move["loss"])
        check_close(row["heal"], move["heal"])
        check_close(sum(v for _, v, _ in hits), row["dealt"])
        assert row["deaths"] == kills
        if not row["transition"]:
            actors.update(scene["enemyIds"])
            if any(u in actors and hp >= 1 for u, hp, _ in hits):
                segments.add(levels)
        for u, amount in impacts:
            if not u:
                continue
            if (levels, u) in contacts:
                balance["repeat"] += amount
            contacts.add((levels, u))
        tick += 1
        if pending:
            at, source = pending
            if scene["room"] != source["room"] and live(scene):
                assert row["arrived"] and scene["chapter"] == "Chapter1"
                holding = dict(
                    level=levels,
                    door=at,
                    entry=tick,
                    target=scene["map"],
                    hp=scene["hp"],
                    gold=scene["gold"],
                    items=scene["items"],
                    continuity=all(scene[k] == source[k] for k in ("hp", "gold", "items")),
                )
                levels += 1
                pending = None
                actors = set(scene["enemyIds"])
                restoring = 0
                response = False
                valid_gate = False
                cleared = False
                claimed = False
                continue
        if holding:
            if live(scene) and scene["dt"] > 0.016 and scene["map"] == holding["target"]:
                restoring += 1
                dx = scene["footX"] - before["footX"]
                side = scene["held"] & 3
                if (
                    side
                    and scene["held"] == button(row["key"])
                    and dx * (1 if side == 2 else -1) > 0.025
                ):
                    response = True
            else:
                restoring = 0
            if restoring >= 10 and response:
                holding["response"] = tick
                holding["continuity"] &= scene["items"] == holding["items"]
                proofs.append(holding)
                holding = None
        death = scene["hp"] <= 0 and not row["transition"]
    assert tick == task["frames"] and start
    check_close(scene["hp"], 100 - balance["loss"] + balance["heal"])
    check_close(balance["unresolved"], 0)
    for k in ("loss", "heal"):
        check_close(balance[k], task[k])
    valid = (
        len(proofs) == task["need"]
        and not death
        and all(
            z["entry"] - z["door"] <= 460 and z["response"] - z["entry"] <= 200 and z["continuity"]
            for z in proofs
        )
        and (task["need"] == 1 or 2 in segments)
    )
    return dict(
        success=int(valid),
        frames=tick,
        actions=actions,
        death=int(death),
        loss=balance["loss"],
        heal=balance["heal"],
        shield=balance["shield"],
        overflow=balance["overflow"],
        repeat=balance["repeat"],
        gates=len(proofs),
        interactions=interactions,
        second=2 in segments,
    )


def decide(rows, choice):
    status = {}
    for name, n, minimum in (
        ("historical", 6, 5),
        ("loop", 1, 0),
        ("fall", 9, 4),
        ("lower", 9, 4),
        ("untrained", 15, 9),
        ("pair", 10, 5),
    ):
        group = [x for x in rows if x["panel"] == name]
        a = [r for r in group if r["arm"] == "A"]
        b = [r for r in group if r["arm"] == choice]
        assert len(a) == len(b) == n
        assert len(set(i["seed"] for i in group)) == n
        counts = Counter(r["room"] for r in b)
        success = Counter(r["room"] for r in b if r["success"])
        total = sum(success.values())
        ref = sum(q["success"] for q in a)
        deaths = sum(q["death"] for q in b)
        ref_deaths = sum(q["death"] for q in a)
        valid = total >= minimum
        if name in ("fall", "lower", "untrained"):
            assert len(counts) == 3 and min(counts.values()) == n // 3
            valid &= all(success[k] >= (2 if name == "untrained" else 1) for k in counts)
        if name == "historical":
            valid &= deaths == 0
        if name in ("pair", "untrained"):
            valid &= total >= ref
        if name == "pair":
            valid &= deaths <= ref_deaths and len(success) >= 2 and len(counts) >= 3
            valid &= len({v["start_sig"] for v in b if v["start_sig"]}) >= 3
        status[name] = dict(
            n=n,
            A=ref,
            B=total,
            dead_A=ref_deaths,
            dead_B=deaths,
            per_layout=dict(success),
            ok=bool(valid),
        )
    status["passed"] = all(v["ok"] for v in status.values())
    return status


def inspect_batch(arc, name):
    base = "reports-ch1/"
    f = base + "registration/" + name + ".json"
    q = arc.read(f)
    directory = base + "runs/" + name + "/"
    session = arc.read(directory + "session.json")
    assert session["lock"] == arc.hash(f) and session["build"] == "20492693"
    assert session["version"] == "v1.09.02.3a3"
    assert all(
        session[x] for x in ("isolated", "removed", "matched", "save_unchanged", "game_exited")
    )
    for src, h in q["files"].items():
        assert arc.hash(src) == h, src
    for src, h in q["dependencies"].items():
        if arc.exists(src):
            assert arc.hash(src) == h, src
    labels = arc.csv(base + "results/" + name + "/episodes.csv")
    assert len(labels) == len(q["plan"]) == len(session["trials"])
    audit = []
    for i, (row, ticket, prescribed) in enumerate(
        zip(labels, session["trials"], q["plan"], strict=True)
    ):
        assert all(ticket[k] == v for k, v in prescribed.items())
        assert ticket["id"] == i == int(row["id"])
        assert ticket["seed"] == int(row["seed"]) and ticket["arm"] == row["arm"]
        if ticket.get("sha256"):
            raw = arc.raw(directory + ticket["file"])
            assert digest(raw) == ticket["sha256"]
        if ticket["status"] in ("technical", "map_mismatch"):
            trial = dict(
                success=0,
                death=int(ticket.get("hp", 100) <= 0),
                error=ticket.get("error", ticket["status"]),
            )
        else:
            trial = game(raw, ticket)
            for k in ("loss", "heal", "shield", "overflow", "repeat", "frames"):
                check_close(trial[k], row[k])
        assert int(row["success"]) == trial["success"] and int(row["death"]) == trial["death"], (
            i,
            trial,
            row["status"],
        )
        audit.append(
            trial
            | dict(
                arm=row["arm"],
                room=row["room"],
                panel=row["panel"],
                seed=ticket["seed"],
                start_sig=row["start_signature"],
            )
        )
    totals = Counter()
    for v in audit:
        for k in (
            "success",
            "death",
            "frames",
            "actions",
            "gates",
            "loss",
            "heal",
            "shield",
            "overflow",
        ):
            totals[k] += v.get(k, 0)
    result = dict(
        name=name,
        trials=len(audit),
        counts=dict(totals),
        session=arc.hash(directory + "session.json"),
    )
    if q["kind"] == "gate":
        result["gate"] = decide(audit, q["candidate"])
        truth = arc.read(base + "results/" + name + "/gate.json")
        assert truth["passed"] == result["gate"]["passed"]
        for panel, rec in result["gate"].items():
            if panel != "passed":
                assert truth[panel]["passed"] == rec["ok"]
    return result


def main():
    if not __debug__:
        raise RuntimeError("Requires assertions")
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--runs", nargs="+", required=True)
    q = p.parse_args()
    arch = Archive(q.root)
    for name in q.runs:
        print(json.dumps(inspect_batch(arch, name), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
