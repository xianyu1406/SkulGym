"""Second implementation. Standard library only. Run in the extracted review directory."""

import csv, json, hashlib, gzip, sys, argparse, zipfile
from pathlib import Path
from collections import defaultdict, Counter
from statistics import mean

ROOT = Path(__file__).resolve().parent


def read(n):
    with (ROOT / n).open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def num(q, k):
    return float(q[k] or 0)


def sha(x):
    return hashlib.sha256(x).hexdigest()


def path_edges(a, b):
    # Build both resource traces, independent of the online controller's intermediate dictionary.
    life = [a["hp"]]
    openings = defaultdict(list)
    used = 0.0
    impacts = []
    death = False
    exception = False
    for e in b["events"]:
        if e["dst"] != a["playerId"] or e["kind"] not in ("prehp", "health"):
            continue
        life.append(e["hp"])
        ref = e["src"], e["move"], e["shot"]
        if e["kind"] == "prehp":
            openings[ref].append(e)
        elif openings[ref]:
            start = openings[ref].pop(0)
            used += max(start["shield"] - e["shield"], 0)
            value = max(0.0, start["hp"] - e["hp"])
            if value:
                impacts.append((ref[0], value, e["key"]))
                if e["dead"] and e["hp"] == 0:
                    death = True
        else:
            exception = True
    life.append(b["hp"])
    loss = sum(x - y for x, y in zip(life, life[1:]) if x > y)
    heal = sum(y - x for x, y in zip(life, life[1:]) if y > x)
    residual = b["taken"] - a["taken"] - loss - used
    excess = (
        residual if death and residual > 0 and not exception and not any(openings.values()) else 0
    )
    return loss, heal, used, excess, residual - excess, impacts


def examine(info, source, old):
    frames = decisions = 0
    ledger = Counter()
    damage = set()
    actors = set()
    crossings = []
    downs = []
    active = False
    intent = None
    receipt = False
    level = 1
    second = False
    successful = []
    gateway = False
    ever = set()
    origin = None
    last_entry = None
    ready = 0
    response = False
    for line in gzip.decompress(source).splitlines():
        sample = json.loads(line)
        kind = sample["kind"]
        if kind == "spawn":
            prev = sample["state"]
            assert (
                prev["hp"] == 100
                and not prev["items"]
                and prev["skull"] == "Skul"
                and not any(prev["traits"])
            )
            assert (
                prev["seed"] == int(info["seed"])
                and not prev["rookie"]
                and prev["difficulty"] == -1
            )
            actors.update(prev["enemyIds"])
            origin = prev
        elif kind == "decision":
            assert sample["t"] == frames
            decisions += 1
            if sample.get("task") == "exit" and sample["code"] == 98:
                goal = sample["object"]
                assert (
                    goal["popup"]
                    and goal["active"]
                    and goal["interactive"]
                    and prev["cleared"]
                    and level in ever
                )
                gateway = True
                intent = frames
                receipt = False
                origin = prev
        elif kind == "frame":
            frames += 1
            b = sample["state"]
            if b["cleared"] and b["enemyCount"] == 0:
                ever.add(level)
            if not sample["transition"]:
                actors.update(b["enemyIds"])
            loss, gain, shield, over, remainder, items = path_edges(prev, b)
            ledger.update(
                dict(loss=loss, heal=gain, shield=shield, overflow=over, residual=abs(remainder))
            )
            if not old:
                assert loss == sample["loss"] and gain == sample["heal"]
                assert over == sample["ledger"]["overflow"] and shield == sample["ledger"]["shield"]
                for uid, value, kind0 in items:
                    if uid:
                        if (level, uid) in damage:
                            ledger["repeat"] += value
                        damage.add((level, uid))
                if (
                    level == 2
                    and any(h[0] in actors and h[1] >= 1 for h in sample["hits"])
                    and not sample["transition"]
                ):
                    second = True
            if old and (loss != sample["loss"] or gain != sample["heal"]):
                downs.append((frames, over, shield))
            if intent == frames - 1:
                receipt = b["held"] == 2048
            if sample["arrived"]:
                assert (
                    gateway and receipt and b["room"] != origin["room"] and b["map"] and b["hp"] > 0
                )
                if not old and int(info["need"]) == 2 and int(info["success"]):
                    assert (
                        b["items"] == origin["items"]
                        and b["gold"] == origin["gold"]
                        and b["hp"] == origin["hp"]
                    )
                last_entry = frames
                response = False
                ready = 0
                crossings.append(frames)
                level += 1
                actors = set(b["enemyIds"])
                active = True
                gateway = False
            elif active:
                ready = ready + 1 if not b["blocked"] and b["dt"] > 0.016 and b["hp"] > 0 else 0
                direction = b["held"] & 3
                if (
                    direction
                    and not b["blocked"]
                    and (b["footX"] - prev["footX"]) * (1 if direction == 2 else -1) > 0.025
                ):
                    response = True
                if ready >= 10 and response:
                    successful.append(frames)
                    active = False
            prev = b
    assert 100 - ledger["loss"] + ledger["heal"] == prev["hp"]
    assert ledger["residual"] == 0
    if old:
        assert all(
            ledger[k] == num(info, v)
            for k, v in [
                ("loss", "damage"),
                ("heal", "heal"),
                ("shield", "shield"),
                ("overflow", "overflow"),
            ]
        )
        assert frames == int(info["frames"])
    else:
        assert frames == int(info["frames"])
        for key in ("loss", "heal", "shield", "overflow"):
            assert ledger[key] == num(info, key)
        assert ledger["repeat"] == num(info, "repeat_hp")
        if int(info["success"]):
            assert len(successful) >= int(info["need"])
            if int(info["need"]) == 2:
                assert second
    return frames, len(downs), decisions


def run(path=None):
    if not __debug__:
        raise RuntimeError("turn assertions on")
    digest = json.loads((ROOT / "digest.json").read_text("utf8"))
    for n, h in digest.items():
        assert sha((ROOT / n).read_bytes()) == h, n
    trials = read("episodes.csv")
    legacy = read("amended-runs.csv")
    assert len(legacy) == 207 and len(trials) == 162
    old = {
        k: sum(num(q, k) for q in legacy)
        for k in ("damage", "heal", "shield", "overflow", "abs_residual")
    }
    print("prior corrected resources", old)
    adj = read("adjustments.csv")
    print(
        "adjusted frames",
        len(adj),
        "lethal",
        sum(num(q, "overflow") > 0 for q in adj),
        "shield",
        sum(num(q, "shield") > 0 for q in adj),
    )
    for group in read("overall.csv"):
        rows = [q for q in trials if q["arm"] == group["arm"] and q["phase"] == group["phase"]]
        assert len(rows) == int(group["n"])
        for col in (
            "success",
            "death",
            "timeout",
            "stall",
            "loss",
            "heal",
            "shield",
            "overflow",
            "repeat_hp",
            "external_repeat",
            "second_hit",
            "second_exit",
            "both",
        ):
            assert num(group, col) == sum(num(q, col) for q in rows)
        assert round(mean(num(q, "weighted") for q in rows), 4) == num(group, "hp_zero")
        print(
            group["phase"],
            group["arm"],
            int(num(group, "success")),
            len(rows),
            "loss",
            group["loss"],
            "heal",
            group["heal"],
            "death",
            group["death"],
            "timeout",
            group["timeout"],
        )
    for phase in (
        "pilot",
        "dev",
        "regress",
        "testseen",
        "safety",
        "blind",
        "chain",
        "novelchain",
        "strict",
    ):
        assigned = json.loads((ROOT / (phase + "-order.json")).read_text("utf8"))
        rows = [r for r in trials if r["phase"] == phase]
        assert len(rows) == len(assigned)
        for i, (r, o) in enumerate(zip(rows, assigned)):
            assert (int(r["id"]), int(r["seed"]), r["arm"], r["start"]) == (
                i,
                o["seed"],
                o["arm"],
                o["expected"],
            )
    for phase in ("blind", "regress", "testseen", "safety", "chain", "novelchain", "strict"):
        bundle = defaultdict(dict)
        for r in trials:
            if r["phase"] == phase:
                bundle[r["seed"]][r["arm"]] = r
        for pair in bundle.values():
            assert len(pair) == 2 and "A" in pair
        outcomes = Counter(
            (v["A"]["success"], next(row for name, row in v.items() if name != "A")["success"])
            for v in bundle.values()
        )
        print("pairs", phase, dict(outcomes))
    z = zipfile.ZipFile(path) if path else None
    totals = Counter()
    for old, data in [(True, legacy), (False, trials)]:
        for v in data:
            p = v["phase"]
            code = int(v["id"])
            short = ("old-" if old else "new-") + p + "-%04d.jsonl.gz" % code
            if z:
                folder = "reports-v5.5" if old else "reports-v5.6"
                framefile = "SkulGym/" + folder + "/" + p + "/%04d.jsonl.gz" % code
                raw = z.read(framefile)
            elif (ROOT / "samples" / short).exists():
                raw = (ROOT / "samples" / short).read_bytes()
            else:
                continue
            if not old:
                assert sha(raw) == v["sha"]
            f, c, d = examine(v, raw, old)
            totals["legacy" if old else "current"] += 1
            totals["frames"] += f
            totals["adjustments"] += c
            totals["decisions"] += d
    if z:
        z.close()
        assert totals["legacy"] == 207 and totals["current"] == 162 and totals["adjustments"] == 38
    print("Independent reconstruction verified", dict(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path)
    run(parser.parse_args().archive)
