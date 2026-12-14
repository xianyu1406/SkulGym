"""Event-led attempt scoring. Selection sees only the first independent factorial panel."""

from common56 import *
from ledger56 import account
from score55 import assess_room, ident, geometry
from concurrent.futures import ProcessPoolExecutor
from statistics import median


def raw(phase, t):
    path = OUT / phase / t["file"]
    assert sha(path) == t["sha256"]
    spawn = None
    decisions = {}
    fs = []
    for q in stream(path):
        if q["kind"] == "spawn":
            spawn = q["state"]
        if q["kind"] == "decision":
            decisions[q["t"]] = q
        if q["kind"] == "frame":
            fs.append((len(fs) + 1, q))
    return spawn, decisions, fs


def details(meta, s, fs, turns, tab):
    variables = Counter()
    seen = set(s["enemyIds"])
    memory = {}
    unknown = {}
    recent = 0
    anchors = set()
    active = None
    last_ground = 0
    events = []
    alerts = []
    prior = s
    verified_strike = None
    for j, f in fs:
        v = f["state"]
        ledger = account(prior, v)
        assert (
            ledger == f["ledger"] and f["loss"] == ledger["damage"] and f["heal"] == ledger["heal"]
        )
        for k in ("shield", "overflow", "residual", "taken", "untied", "unmatched", "identity"):
            variables[k] += ledger[k]
        variables["residual_abs"] += abs(ledger["residual"])
        if v["grounded"]:
            last_ground = j
        if j - 1 in turns:
            active = turns[j - 1]
            alert = active.get("risk", [])
            old = active.get("pre_risk_key", active["code"])
            key = active["code"]
            valid = not prior["blocked"] and active["task"] != "transition"
            variables["valid_windows"] += valid
            variables["interventions"] += old != key
            variables["rerouted"] += active["nav"] in (
                "backtrack",
                "supported_drop",
                "return_to_fork",
                "follow_impulse",
                "transfer_impulse",
                "seek_descent",
                "extend_impulse",
                "cross_lip",
            )
            if valid:
                alerts.extend((j - 1, b["uid"], b["eta"]) for b in alert)
            group = fs[j - meta["begin"] - 1 : j - meta["begin"] + 3]
            dash = any(x["dash"] for _, x in group)
            receipt = v["held"] == wire54(f["key"])
            variables["requested_dash"] += 6 <= key <= 8
            variables["effective_dash"] += 6 <= key <= 8 and dash
            variables["risk_dash"] += 6 <= key <= 8 and old != key
            variables["risk_dash_accepted"] += 6 <= key <= 8 and old != key and dash
            variables["risk_jump"] += 3 <= key <= 5 and old != key
            jump = any(
                x["state"]["airJumpCount"] > prior["airJumpCount"]
                or x["state"]["vy"] > max(4.0, prior["vy"] + 6)
                for _, x in group
            )
            variables["risk_jump_accepted"] += 3 <= key <= 5 and old != key and jump
            tab["intents"].append(
                meta
                | dict(
                    t=j - 1,
                    task=active["task"],
                    nav=active["nav"],
                    mode=prior["motionClip"],
                    x=prior["footX"],
                    y=prior["footY"],
                    vy=prior["vy"],
                    aim=typed((active.get("path") or {}).get("aim")),
                    goal=active.get("slot"),
                    graph_edges=active.get("graph_edges"),
                    cells=active.get("known_cells"),
                    before=old,
                    after=key,
                    mask=v["held"],
                    received=int(receipt),
                    ready=prior["dashReady"],
                    cooldown=prior["dashCd"],
                    dash=int(dash),
                    jump=int(jump),
                    intervention=active.get("risk_vote"),
                    warnings=typed(alert),
                    candidates=typed(active.get("routes", [])),
                )
            )
            if active.get("edge_result"):
                tab["connections"].append(meta | active["edge_result"])
            if key == 96 or (3 <= key <= 5 and prior["grounded"]):
                next_ground = None
                left = False
                ceiling = False
                for k, step in fs[j - meta["begin"] - 1 : j - meta["begin"] + 89]:
                    post = step["state"]
                    left |= not post["grounded"]
                    ceiling |= bool(post["ceiling"])
                    if left and post["grounded"]:
                        next_ground = k
                        break
                first = (prior["footX"], prior["footY"])
                land = (post["footX"], post["footY"])
                reached = bool(
                    next_ground and (abs(first[0] - land[0]) > 1.2 or abs(first[1] - land[1]) > 0.7)
                )
                fallen = bool(next_ground and first[1] - land[1] > 0.7)
                variables["drop_requests"] += key == 96
                variables["drop_ok"] += key == 96 and fallen
                variables["stationary_jump"] += key != 96 and not reached
                tab["landings56"].append(
                    meta
                    | dict(
                        t=j - 1,
                        command=key,
                        origin=first,
                        aim=(active.get("path") or {}).get("aim"),
                        nav=active["nav"],
                        target=active.get("slot"),
                        actual=land,
                        touchdown=next_ground,
                        ceiling=ceiling,
                        progress=reached,
                        descended=fallen,
                    )
                )
        if not f["transition"]:
            seen.update(v["enemyIds"])
        if not f["transition"] and any(u in seen and hp >= 1 for u, hp, *rest in f["hits"]):
            if verified_strike is None:
                verified_strike = j
        for a in ledger["contacts"]:
            src = a["uid"]
            lost = a["damage"]
            ranged = src not in seen and a["channel"] == "Ranged" and bool(src)
            damaging = lost > 0 and bool(src)
            back = memory.get(src) if damaging else None
            repeated = unknown.get(src) if ranged and damaging else None
            if damaging:
                variables["harm_events"] += 1
                memory[src] = j
                variables["repeat_events"] += back is not None
                if back is not None:
                    variables["repeat_hp"] += lost
                if ranged:
                    variables["external"] += lost
                    variables["external_n"] += 1
                    unknown[src] = j
                    if repeated is not None:
                        variables["external_repeat"] += lost
                        variables["external_repeat_n"] += 1
                    if prior["vy"] < 0 and not prior["grounded"]:
                        variables["fall_hp"] += lost
                    events.append((j, src, lost, repeated))
            tab["health-events"].append(
                meta
                | dict(
                    t=j,
                    **a,
                    prior=back,
                    prior_external=repeated,
                    external=ranged,
                    x=v["footX"],
                    y=v["footY"],
                    grounded_before=prior["grounded"],
                    vy=prior["vy"],
                    floor=surface(v),
                    first_after_ground=last_ground,
                )
            )
        prior = v
    for t, u, h, previous in events:
        times = [t - j for j, sid, lead in alerts if sid == u and 9 <= t - j <= 20]
        if previous is not None and times:
            variables["recalled"] += 1
            variables["covered"] += h
        if previous is None:
            variables["first_contacts"] += 1
        tab["predictions"].append(
            meta
            | dict(
                tick=t,
                source=u,
                damage=h,
                previous=previous,
                lead=max(times, default=None),
                positive_windows=len(times),
            )
        )
    for j, u, lead in alerts:
        following = [
            t - j for t, sid, h, p in events if p is not None and sid == u and 0 < t - j <= 20
        ]
        label = (
            "positive"
            if any(x >= 9 for x in following)
            else "late"
            if following
            else "censored"
            if j + 20 > meta["begin"] + len(fs)
            else "negative"
        )
        variables["alerts"] += 1
        variables[label] += 1
        tab["alerts"].append(
            meta | dict(t=j, source=u, forecast=lead, label=label, actual=following)
        )
    variables["duplicates"] = variables["positive"] - variables["recalled"]
    fields = "shield overflow residual taken untied unmatched identity residual_abs valid_windows interventions rerouted requested_dash effective_dash risk_dash risk_dash_accepted risk_jump risk_jump_accepted drop_requests drop_ok stationary_jump harm_events repeat_events repeat_hp external external_n external_repeat external_repeat_n fall_hp recalled covered first_contacts alerts positive late censored negative duplicates".split()
    return dict(verified_strike=verified_strike, **{k: variables[k] for k in fields})


def one(job):
    phase, t = job
    table = defaultdict(list)
    meta = ident(phase, t)
    s, turns, fs = raw(phase, t)
    assert s is not None and t["map"] == s["map"] and t["seed"] == s["seed"]
    start = 0
    need = t["need"]
    results = []
    for leg in range(1, need + 1):
        segment = [v for v in fs if v[1]["level"] == leg]
        if not segment and leg > 1:
            break
        stop = segment[-1][0] if segment else start
        info = meta | dict(level=leg, begin=start, room=s["map"])
        measures = assess_room(
            info, s, segment, turns, stop, need, dict(t, restored=t.get("restored", [])), table
        )
        measures.update(details(info, s, segment, turns, table))
        measures["accepted"] = int(t["status"] not in ("technical", "map_mismatch"))
        measures["success"] *= measures["accepted"]
        table["rooms"].append(measures)
        results.append(measures)
        if not measures["loaded"]:
            break
        start = stop
        s = segment[-1][1]["state"]
    a = results[0]
    b = results[1] if len(results) > 1 else None
    valid = bool(a["accepted"])
    links = table["transfer"]
    integrity = all(
        r["inventory_matches"] and r["hp_change"] == 0 and r["delta_gold"] == 0 for r in links
    )
    second = bool(b and b["verified_strike"])
    passed = bool(
        valid
        and len(results) == need
        and all(v["success"] for v in results)
        and (need == 1 or second and integrity)
    )

    def total(k):
        return sum(v[k] for v in results)

    if valid:
        assert abs(total("loss") - t["loss"]) < 1e-5 and abs(total("heal") - t["heal"]) < 1e-5
        assert total("unmatched") == 0 and total("residual_abs") < 1e-5
        assert abs(t["hp"] - (100 + total("heal") - total("loss"))) < 1e-5
    phase_end = results[-1]
    attempted = meta | dict(
        status=t["status"],
        valid=int(valid),
        need=need,
        success=int(passed),
        first=a["success"],
        first_hp=a["exit_hp"],
        second_seen=int(bool(b and b["enemies"])),
        second_map=a["next_map"],
        second_hit=int(second),
        second_clear=int(bool(b and b["confirmed"])),
        second_exit=int(bool(b and b["success"])),
        integrity=int(integrity and bool(links)),
        stage=phase_end["level"],
        failure=next(
            (r["result"] for r in results if not r["success"]), "ok" if passed else "continuity"
        ),
        death=int(any(q["died"] for q in results)),
        timeout=int("timeout" in t["status"]),
        stall=int(any(q["stuck"] for q in results)),
        gap=max(q["longest_gap"] for q in results),
        frames=len(fs),
        exit_hp=phase_end["exit_hp"] if passed else None,
        weighted=phase_end["exit_hp"] if passed else 0,
        end=t.get("hp"),
        **{
            k: total(k)
            for k in "loss heal shield overflow taken residual_abs repeat_hp repeat_events external external_repeat external_repeat_n fall_hp harm_events kills interventions rerouted requested_dash effective_dash risk_dash risk_dash_accepted risk_jump risk_jump_accepted valid_windows drop_requests drop_ok stationary_jump first_contacts recalled covered alerts positive negative duplicates late censored eligible received both gear_offer gear_ok retained coin_ok skipped_head post_death_loss".split()
        },
        reached_rooms=len(results),
        first_geometry=a["start_signature"],
        first_spawn=a["first_signature"],
        composition=a["composition"],
        sha=t["sha256"],
        file=t["file"],
        error=t.get("error"),
    )
    table["episodes"].append(attempted)
    return dict(table)


def total(rows):
    def v(k):
        return sum(float(x[k] or 0) for x in rows)

    wins = [x for x in rows if int(x["success"])]
    return dict(
        n=len(rows),
        physical=len({r["first_geometry"] for r in rows}),
        spawns=len({r["first_spawn"] for r in rows}),
        combos=len({r["composition"] for r in rows}),
        **{
            k: v(k)
            for k in "valid success first second_hit second_clear second_exit death timeout stall loss heal shield overflow taken residual_abs repeat_hp repeat_events external external_repeat external_repeat_n fall_hp harm_events kills interventions rerouted requested_dash effective_dash risk_dash risk_dash_accepted risk_jump risk_jump_accepted valid_windows drop_requests drop_ok stationary_jump first_contacts recalled covered alerts positive negative duplicates late censored eligible received both gear_offer gear_ok retained coin_ok skipped_head post_death_loss reached_rooms".split()
        },
        hp_success=round(v("exit_hp") / len(wins), 4) if wins else None,
        hp_zero=round(v("weighted") / len(rows), 4),
        loss_room=round(v("loss") / v("reached_rooms"), 4),
        mean_loss=round(v("loss") / len(rows), 4),
        gap=max(int(x["gap"]) for x in rows),
        median=median(int(x["frames"]) for x in wins) if wins else None,
        per1000=round(1000 * v("negative") / max(v("valid_windows"), 1), 5),
    )


def build(out, panels):
    out.mkdir(parents=True, exist_ok=True)
    tabs = defaultdict(list)
    with ProcessPoolExecutor(max_workers=3) as pool:
        for phase in panels:
            for part in pool.map(one, [(phase, t) for t in trials(phase)]):
                for name, rows in part.items():
                    tabs[name].extend(rows)
            print(phase, len(tabs["episodes"]), flush=True)
    for name, keys in [("overall", ["phase", "arm"]), ("families", ["phase", "arm", "start"])]:
        tabs[name] = [k | total(rows) for k, rows in group(tabs["episodes"], *keys)]
    for name, rows in tabs.items():
        if rows:
            csvout(out / (name + ".csv"), rows)
    return tabs


if __name__ == "__main__":
    build(OUT / "results", read(OUT / "panels.json"))
