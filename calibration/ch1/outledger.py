"""Independently account for nested outgoing health receipts.

Game callbacks can run another effect before the first callback returns. The
same fall 912 -> 892 must not count on both the inner and outer calls. Separate
targets maintain independent stacks. A target debit is assigned once, at its
first observation, and confirmed only by its own positive damage callback.
Original counts, raw outcomes and health are never modified.
"""

import csv, sys, argparse, hashlib, json, gzip, io, math
from collections import defaultdict, Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, digest
from independent_chapter import outgoing


def adjusted(pre, now):
    active = defaultdict(list)
    hp = {}
    issues = []
    result = []
    deaths = set()
    for i, e in enumerate(now["events"]):
        kind = e["kind"]
        if kind == "death" and e["dead"]:
            deaths.add(e["src"])
        if kind not in ("health", "prehp"):
            continue
        uid = e["dst"]
        if uid == pre["playerId"]:
            continue
        chain = active[uid]
        key = e["src"], e["move"], e["shot"]
        level = e["hp"]
        if level is None:
            continue
        old = hp.get(uid, level)
        if chain and old > level:
            chain[-1]["loss"] += old - level
            chain[-1]["after"] = level
        hp[uid] = level
        if kind == "prehp":
            chain.append(dict(key=key, loss=0.0, after=level, at=i))
            continue
        if not chain or chain[-1]["key"] != key:
            if key[0] == pre["playerId"]:
                issues.append((uid, i, "unmatched"))
            # A malformed stack cannot prove player attribution.
            chain.clear()
            continue
        hit = chain.pop()
        if key[0] == pre["playerId"] and hit["loss"] > 0 and e.get("amount", 0) > 0:
            result.append((uid, hit["loss"], hit["after"]))
    for uid, chain in active.items():
        if any(h["key"][0] == pre["playerId"] for h in chain):
            issues.append((uid, len(chain), "open"))
    return result, deaths, issues


def compare(raw, ticket, proof, config):
    assert hashlib.sha256(raw).hexdigest() == ticket["sha256"]
    names = {}
    hero = set()
    tree = set()
    loss = Counter()
    previous = Counter()
    deductions = []
    observed = Counter()
    eliminated = set()
    zero = set()
    changed = Counter()
    clipped = Counter()
    oldphase = Counter()
    newphase = Counter()
    mid = 0
    before = None
    t = 0
    issues = []
    reset = proof.get("phases", {}).get("1")

    def actors(s):
        for j, (uid, name) in enumerate(zip(s["enemyIds"], s["enemyNames"], strict=True)):
            key = (s["room"], uid)
            names[key] = name
            if name in config.get("boss", []):
                tree.add(key)
            if name in config.get("mid", []) or (
                config.get("identify_mid")
                and name == "Unspecified"
                and not s["cleared"]
                and 350 < s["enemies"][13 * j + 5] < 2800
            ):
                hero.add(key)

    for line in gzip.GzipFile(fileobj=io.BytesIO(raw)):
        rec = json.loads(line)
        if rec["kind"] == "spawn":
            before = rec["state"]
            actors(before)
            continue
        if rec["kind"] != "frame":
            continue
        t += 1
        s = rec["state"]
        idx = before["room"]
        phase = int(reset is not None and t > reset)
        if before["playerId"] == s["playerId"]:
            old, _ = outgoing(before, s)
            new, dead, mismatch = adjusted(before, s)
            issues.extend([dict(t=t, entity=k, event=at, reason=text) for k, at, text in mismatch])
            original = Counter()
            verified = Counter()
            for uid, delta, remaining in old:
                original[uid] += delta
                if (idx, uid) in names:
                    previous[idx] += delta
                if (idx, uid) in tree:
                    oldphase[phase] += delta
            for uid, delta, remaining in new:
                verified[uid] += delta
                if (idx, uid) in names:
                    loss[idx] += delta
                if (idx, uid) in tree:
                    newphase[phase] += delta
                    if remaining == 0:
                        zero.add(uid)
                if (idx, uid) in hero:
                    mid += delta
            for uid in dead:
                if (idx, uid) in tree:
                    eliminated.add(uid)
            for uid in set(original) | set(verified):
                if abs(original[uid] - verified[uid]) > 1.0e-5:
                    deductions.append(
                        dict(
                            batch=ticket["panel"],
                            id=ticket["id"],
                            room=idx,
                            tick=t,
                            uid=uid,
                            kind=names.get((idx, uid), "unbound"),
                            pre=original[uid],
                            net=verified[uid],
                            excess=original[uid] - verified[uid],
                        )
                    )
            if tree:
                latest = {v: s["enemies"][13 * j + 4] for j, v in enumerate(s["enemyIds"])}
                for j, v in enumerate(before["enemyIds"]):
                    if (idx, v) not in tree:
                        continue
                    if v in latest or v in dead:
                        delta = before["enemies"][13 * j + 4] - latest.get(v, 0)
                        observed[phase] += max(0, delta)
        actors(s)
        before = s
    assert t == proof["frames"]
    assert abs(sum(oldphase.values()) - proof["damage_to_boss"]) < 1.0e-4, (
        ticket["id"],
        oldphase,
        proof["damage_to_boss"],
    )
    gates = {q["room"] for q in proof["rooms"] if q["active"] and not (q["boss"] or q["mid"])}
    positives = all(loss[k] > 0 for k in gates)
    if proof["full"]:
        assert not issues and mid > 0 and positives, (ticket["id"], issues, mid, loss)
        assert all(newphase[j] > 0 for j in (0, 1)) and eliminated & zero
        assert newphase[0] <= observed[0] + 0.002 and newphase[1] <= observed[1] + 0.002, (
            newphase,
            observed,
        )
    return dict(
        id=ticket["id"],
        seed=ticket["seed"],
        sha=ticket["sha256"],
        status=proof["status"],
        full=proof["full"],
        rooms=dict(loss),
        old_rooms=dict(previous),
        all_hits_positive=positives,
        mid=mid,
        boss=sum(newphase.values()),
        phase=dict(newphase),
        old_phase=dict(oldphase),
        old_boss=sum(oldphase.values()),
        observed=dict(observed),
        dead=sorted(eliminated & zero),
        issues=issues,
        changes=deductions,
    )


def recalc(arc, name):
    prefix = "reports-ch1/"
    path = prefix + "runs/" + name + "/"
    reg = arc.read(prefix + "registration/" + name + ".json")
    data = arc.read(path + "session.json")
    verdict = arc.read(prefix + "results/" + name + "/chapter-proof.json")
    assert (
        verdict["registry"] == arc.hash(prefix + "registration/" + name + ".json") == data["lock"]
    )
    assert all(
        data.get(k) for k in ("matched", "save_unchanged", "isolated", "game_exited", "removed")
    )
    rows = arc.read(prefix + "results/" + name + "/steps.json")
    ans = []
    assert len(rows) == len(reg["plan"]) == len(data["trials"])
    for i, (k, t, u) in enumerate(zip(reg["plan"], data["trials"], rows, strict=True)):
        assert t["id"] == u["id"] == i and t["seed"] == u["seed"] == k["seed"]
        if t["status"] in ("technical", "map_mismatch"):
            assert not u["full"]
            ans.append(dict(id=i, status=t["status"], full=False, changes=[], issues=[]))
            continue
        v = compare(arc.raw(path + t["file"]), t, u, reg["config"])
        ans.append(v)
        if v["old_boss"] or v["issues"]:
            print(
                name,
                i,
                "boss",
                v["old_boss"],
                "->",
                v["boss"],
                v["phase"],
                "observed",
                v["observed"],
                "issues",
                len(v["issues"]),
                flush=True,
            )
    assert sum(bool(r["full"]) for r in ans) == verdict["full"]
    return ans


def run(root, names, write):
    archive = Archive(root)
    for name in names:
        rows = recalc(archive, name)
        events = [e for w in rows for e in w["changes"]]
        home = "reports-ch1/outgoing/" + name + "/"
        if write:
            dest = root / home
            dest.mkdir(parents=True, exist_ok=False)
            with (dest / "corrections.json").open("x", encoding="utf8") as f:
                json.dump(rows, f, ensure_ascii=False, indent=1)
            if events:
                with (dest / "events.csv").open("x", encoding="utf-8-sig", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=list(events[0]))
                    w.writeheader()
                    w.writerows(events)
        else:
            assert json.loads(json.dumps(rows)) == archive.read(home + "corrections.json")
        print(
            name,
            len(rows),
            "changes",
            len(events),
            "adjustment",
            round(sum(e["excess"] for e in events), 4),
            "issues",
            sum(len(r["issues"]) for r in rows),
            flush=True,
        )


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--runs", nargs="+", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    run(args.root, args.runs, args.write)
