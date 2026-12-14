"""Second scorer: Python standard library, no project modules, no game."""

from pathlib import Path
import argparse, json, csv, gzip, hashlib, statistics, math, collections, random, zipfile


def read(base, name):
    with (base / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check(f):
    return hashlib.sha256(f).hexdigest()


def pos(v, k):
    return float(v[k] or 0)


def raw_check(data, ep, room):
    decoded = (json.loads(r) for r in gzip.decompress(data).splitlines())
    first = None
    previous = None
    frames = 0
    levels = collections.defaultdict(list)
    change = False
    entered = []
    deltas = 0
    gains = 0
    latest_gate = {}
    sealed = False
    postload = 0
    for r in decoded:
        if r["kind"] == "spawn":
            first = previous = r["state"]
            assert first["hp"] == 100 and not first["items"] and not first["blocked"]
            assert first["skull"] == "Skul" and not any(first["traits"]) and not first["rookie"]
            assert first["difficulty"] == -1
        elif r["kind"] == "decision":
            assert frames == r["t"]
            if r["code"] == 98 and r["task"] == "exit":
                assert previous["cleared"] and r["zero"] is not None
                assert r["object"]["active"] and r["object"]["popup"] and r["object"]["interactive"]
                latest_gate[r["t"]] = previous
        elif r["kind"] == "frame":
            s = r["state"]
            frames += 1
            levels[int(r["level"])].append((frames, s, r))
            change |= bool(s["skull"] and s["skull"] != "Skul" or s.get("nextSkull"))
            if r["arrived"]:
                entered.append(frames)
                assert s["map"] and s["hp"] > 0
            deltas += r["loss"]
            gains += r["heal"]
            previous = s
    assert frames == int(ep["length"]) and deltas == pos(ep, "loss") and gains == pos(ep, "heal")
    if change:
        assert ep["success"] == "0"
    ledger = [v for v in room if v["phase"] == ep["phase"] and v["id"] == ep["id"]]
    for v in ledger:
        segment = levels[int(v["level"])]
        if not segment:
            continue
        if int(v["success"]):
            pulse, started, restored = map(int, [v["door_tick"], v["loaded"], v["restored"]])
            assert pulse in latest_gate and started in entered and started < restored
            assert (
                any(s["enemyCount"] == 0 and s["cleared"] and t <= pulse for t, s, r in segment)
                or v["zero_final"] == v["begin"]
            )
            assert any(s["held"] == 2048 and t == pulse + 1 for t, s, r in segment)
        if int(v["gear_ok"]):
            assert v["object"] == "Chest" and v["gear_input"] and v["gear_gain"]
            assert any(t == int(v["gear_gain"]) and v["gear"] in s["items"] for t, s, r in segment)
            if int(v["retained"]):
                assert any(r["arrived"] and v["gear"] in s["items"] for t, s, r in segment)
        if int(v["coin_ok"]):
            assert v["object"] == "GoldReward" and pos(v, "gold_net") > 0 and v["gold_gain_tick"]
        if v["last_kill"]:
            after = sum(r["loss"] for t, s, r in segment if t > int(v["last_kill"]))
            assert after == pos(v, "post_kill_loss")
            assert (after if int(v["after_last_valid"]) else 0) == pos(v, "post_death_loss")
    return frames


def review(base, archive=None):
    assert __debug__
    for file, digest in json.loads((base / "digest.json").read_text(encoding="utf8")).items():
        assert check((base / file).read_bytes()) == digest, file
    ep = read(base, "episodes.csv")
    rooms = read(base, "rooms.csv")
    assert len({(q["phase"], q["id"]) for q in ep}) == len(ep)
    assert all(
        sum(q["phase"] == phase for q in ep) == n
        for phase, n in [
            ("K", 33),
            ("K1", 33),
            ("S1", 60),
            ("T1", 10),
            ("N", 20),
            ("L", 10),
            ("F", 15),
        ]
    )
    for group in ("K", "K1", "S1", "T1", "N", "F", "L"):
        expect = json.loads((base / (group + "-order.json")).read_text(encoding="utf8"))
        seen = [v for v in ep if v["phase"] == group]
        for i, (t, row) in enumerate(zip(expect, seen, strict=True)):
            assert int(row["id"]) == i and str(t["seed"]) == row["seed"] and t["arm"] == row["arm"]
    assert (base / "K-order.json").read_bytes() == (base / "K1-order.json").read_bytes()
    for prefix in ["S", "T"]:
        assert (base / (prefix + "-order.json")).read_bytes() == (
            base / (prefix + "1-order.json")
        ).read_bytes()
    trial = lambda x: (x["phase"], x["id"], x["level"])
    contact = collections.Counter()
    for e in read(base, "contacts.csv"):
        contact[trial(e)] += pos(e, "hp")
    for r in rooms:
        assert contact[trial(r)] == pos(r, "loss"), trial(r)
    for r in ep:
        parts = [p for p in rooms if r["phase"] == p["phase"] and r["id"] == p["id"]]
        assert len(parts) in (1, 2)
        assert sum(pos(p, "loss") for p in parts) == pos(r, "loss")
        assert sum(pos(p, "heal") for p in parts) == pos(r, "heal")
        assert int(parts[0]["success"]) == int(r["first"])
        if len(parts) == 2:
            assert parts[1]["start_hp"] == parts[0]["entry_hp"]
            assert parts[0]["loaded_gold"] == parts[1]["initial_gold"]
            assert parts[0]["end_items"] == parts[1]["start_items"]
        if r["phase"] == "T1" and r["success"] == "1":
            assert (
                len(parts) == 2
                and r["second_engaged"] == "1"
                and sum(int(p["success"]) for p in parts) == 2
            )
    official = [q for q in rooms if q["level"] == "1" and not q["phase"].startswith("D")]
    for h in read(base, "health.csv"):
        group = [r for r in official if r["phase"] == h["phase"] and r["arm"] == h["arm"]]
        assert len(group) == int(h["n"])
        for a, b in [
            ("completed", "success"),
            ("received", "received"),
            ("total_loss", "loss"),
            ("total_heal", "heal"),
            ("both", "both"),
            ("retained", "retained"),
            ("died", "died"),
            ("stuck", "stuck"),
        ]:
            assert pos(h, a) == sum(pos(v, b) for v in group)
        won = [pos(r, "exit_hp") for r in group if r["success"] == "1"]
        if won:
            assert round(statistics.mean(won), 4) == pos(h, "mean_exit")
        print(
            h["phase"],
            h["arm"],
            h["completed"],
            "/",
            h["n"],
            "exits; mean HP successful / failures as zero",
            h["mean_exit"],
            h["exit_or_zero"],
            "loss",
            h["total_loss"],
            "heal",
            h["total_heal"],
            "received",
            h["received"],
            "/",
            h["eligible"],
            "joint",
            h["both"],
        )
    links = read(base, "transfer.csv")
    for q in links:
        assert int(q["from_index"]) != int(q["to_index"])
        assert int(q["pressed"]) < int(q["arrived"]) < int(q["ready"])
        assert pos(q, "loaded_hp") - pos(q, "before_hp") == pos(q, "hp_change")
        assert pos(q, "loaded_gold") - pos(q, "before_gold") == pos(q, "delta_gold")
        assert int(q["inventory_matches"]) == int(
            q["before_items"] == q["loaded_items"] == q["ready_items"]
        )
    for phase in ["K1", "S1"]:
        for a in ["near", "budget", "student"]:
            pool = [r for r in official if r["phase"] == phase and r["arm"] == a]
            if a == "near":
                reference = {r["seed"]: r for r in pool}
                continue
            assert set(reference) == {r["seed"] for r in pool}
            gaps = collections.defaultdict(list)
            for r in pool:
                gaps[r["room"]].append(pos(reference[r["seed"]], "loss") - pos(r, "loss"))
            positive = sum(sum(x) > 0 for x in gaps.values())
            negative = sum(sum(x) < 0 for x in gaps.values())
            n = positive + negative
            p = min(
                1.0, 2 * sum(math.comb(n, i) for i in range(min(positive, negative) + 1)) / 2**n
            )
            print(
                phase,
                a,
                "vs near, loss advantage by family",
                dict((k, sum(v)) for k, v in sorted(gaps.items())),
                "paired sign p",
                p,
            )
    cases = ticks = 0
    bundle = zipfile.ZipFile(archive) if archive else None
    for t in ep:
        fn = t["phase"] + "-" + t["file"]
        if bundle:
            data = bundle.read("SkulGym/reports-v5.5/" + t["phase"] + "/" + t["file"])
        elif (base / "samples" / fn).exists():
            data = (base / "samples" / fn).read_bytes()
        else:
            continue
        assert check(data) == t["sha"]
        ticks += raw_check(data, t, rooms)
        cases += 1
    if bundle:
        bundle.close()
    print("Independent totals and raw evidence verified", cases, ticks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--archive", type=Path, help="Optional full experiment archive for all raw trials"
    )
    review(Path(__file__).resolve().parent, parser.parse_args().archive)
