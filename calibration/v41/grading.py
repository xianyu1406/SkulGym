"""Episode adjudication for 4.1, preserving original V4 audit code and target IDs."""

from collections import Counter
from common41 import OUT, OLD, csvout, rows, read
from judge import assess


def attacks(frames):
    phases = Counter()
    stats = dict(
        attack_requests=0,
        attack_starts=0,
        dash_requests=0,
        dash_starts=0,
        miss=0,
        attack_damage=0,
        ineffective=0,
    )
    for r in frames:
        key = r.get("cmd", 0)
        stats["attack_requests"] += int(9 <= key <= 11)
        stats["dash_requests"] += int(6 <= key <= 8)
        stats["dash_starts"] += int(bool(r.get("dash")))
        stats["attack_starts"] += int(r.get("began") in (1, 2))
        events = r.get("events")
        if events is None:
            if r["cast"]:
                phases[r["cast"]] += 1
                stats["miss"] += int(not r.get("any_hit"))
            stats["attack_damage"] += sum(a.get("hit", 0) for a in r.get("actors", []))
        else:
            player = r["player"]
            seen = set()
            hits = set()
            pre = {}
            for e in events:
                if e["src"] != player:
                    continue
                pair = (e["move"], e["shot"])
                if e["kind"] == "cast" and pair not in seen:
                    assert e["clip"] in ("AttackA", "AttackB")
                    phases[1 if e["clip"] == "AttackA" else 2] += 1
                    seen.add(pair)
                ref = (*pair, e["dst"])
                if e["kind"] == "prehp":
                    pre[ref] = e["hp"]
                if e["kind"] == "health" and e["tag"] == "Basic":
                    delta = max(0, pre.pop(ref) - e["hp"])
                    if delta > 0:
                        hits.add(pair)
                        stats["attack_damage"] += delta
            stats["miss"] += len(seen - hits)
    stats.update(casts=sum(phases.values()), attack_A=phases[1], attack_B=phases[2])
    # Surplus estimates are conservative when a queued strike or a close boundary spans windows.
    stats["ineffective"] = max(0, stats["attack_requests"] - stats["attack_starts"]) + max(
        0, stats["dash_requests"] - stats["dash_starts"]
    )
    return stats


def grade(initial, frames, exam, reason=None):
    a = assess(initial, frames, exam, reason)
    a["weighted_v4"] = a["casts"]
    a.update(attacks(frames))
    a["whiffs"] = a["miss"]
    wind = {(e["id"], e["seq"]) for e in initial["actors"] if e["wind"]}
    a["b1"] = bool(a["clean"] and any((v[3], v[4]) in wind and v[0] == 0 for v in a["links"]))
    a["b1_contact"] = any((v[3], v[4]) in wind and v[0] == 0 for v in a["confirmed_times"])
    a["route"] = (
        "technical"
        if reason in ("technical", "unconfirmed", "invalid_binding", "aborted")
        else "hurt"
        if a["loss"]
        else "incomplete"
        if not a["clean"]
        else "target_chain"
        if a["full"]
        else "other_chain"
        if a["chain_any"]
        else "initial_counter"
        if a["b1"]
        else "later_counter"
        if a["clean_counter"]
        else "other_contact"
        if a["contacts"]
        else "dash_out"
        if a["displaced"]
        else "walk_out"
        if a["walking"]
        else "missed_by_enemy"
        if a["attacked"]
        else "suppression"
        if a["interrupts"]
        else "no_cast"
    )
    return a


def recount(folder):
    data = []
    for q in read(OLD / "live/session.json")["trials"]:
        tape = rows(OLD / "live" / q["file"])
        r = grade(
            next(x for x in tape if x["kind"] == "initial"),
            [x for x in tape if x["kind"] == "frame"],
            q["exam"],
        )
        assert r["weighted_v4"] == q["summary"]["casts"] and r["miss"] == q["summary"]["whiffs"]
        data.append(
            {k: q[k] for k in ("id", "name", "rep", "policy", "exam")}
            | {k: v for k, v in r.items() if not isinstance(v, list)}
        )
    csvout(folder / "v4-corrected.csv", data)
    totals = []
    for p in sorted({t["policy"] for t in data}):
        sub = [t for t in data if t["policy"] == p]
        totals.append(
            dict(
                policy=p,
                n=len(sub),
                b1=sum(r["b1"] for r in sub if r["exam"] == "ready"),
                **{
                    k: sum(r[k] for r in sub)
                    for k in (
                        "attack_requests",
                        "attack_starts",
                        "weighted_v4",
                        "attack_A",
                        "attack_B",
                        "casts",
                        "miss",
                        "damage",
                        "attack_damage",
                        "dash_requests",
                        "dash_starts",
                        "ineffective",
                    )
                },
            )
        )
    csvout(folder / "v4-summary.csv", totals)
    print(totals)


if __name__ == "__main__":
    recount(OUT / "results")
