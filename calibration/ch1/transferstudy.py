"""Diagnostics of route execution. Only already scored development histories."""

from basech import *
from inspectch import sample, framegroup
from statistics import mean, median


def study(label, index):
    trials = runs(label)
    t = trials[index]
    assert t["map"][:2] in DEV
    frames = []
    starts = []
    landed = []
    distinct = set()
    last = None
    motions = defaultdict(list)
    for i, s, d, r in sample(label, index, None):
        if r["transition"]:
            break
        v = r["state"]
        if i == d["t"]:
            vote = d.get("flight")
            if vote and vote["t"] == i:
                edge = d["path"]["edge"]
                starts.append(
                    dict(
                        t=i,
                        component=vote["source"],
                        policy=t["arm"],
                        learn=vote["learned"],
                        chosen=vote["choice"],
                        score=vote["value"],
                        feature=vote["feature"],
                        direction=vote["d"],
                        goal=(vote["aim"], vote["y"]),
                        start=(s["footX"], s["footY"]),
                        ready=s["dashReady"],
                        landing=edge["landing"],
                        local=s["localSurface"],
                        uid=d.get("slot"),
                        command=d["code"],
                        deck=d.get("site"),
                        opportunity=(s["rays"][4], s["motionClip"], s["airJumpCount"]),
                    )
                )
        if r["key"] in (12, 13, 14):
            motions["throw"].append(i)
        for u, h, k, b, c in r["hits"]:
            if c == "Skill":
                motions["skill"].append((i, u, h))
        if s["grounded"] and not v["grounded"]:
            motions["takeoff"].append(i)
        if v["grounded"] and not s["grounded"]:
            landed.append(i)
        f = (round(v["footX"] / 1.5), round(v["footY"]))
        grows = v["grounded"] and f not in distinct
        if v["grounded"]:
            distinct.add(f)
        frames.append(
            (
                r["loss"],
                r["dealt"],
                grows,
                v["hp"],
                v["footX"],
                v["footY"],
                r["dash"],
                v["ceiling"],
                v["wallLeft"] or v["wallRight"],
                v["airJumpCount"],
                v["motionClip"],
            )
        )
    rows = []
    for r in starts:
        i = r["t"]
        g = r["goal"]
        edge = r["landing"]
        departure = next((j for j in motions["takeoff"] if 0 <= j - i <= 4), None)
        touchdown = (
            None
            if departure is None
            else next((j for j in landed if 0 < j - departure <= 152), None)
        )
        n = min(touchdown + 1 if touchdown is not None else i + 152, len(frames))
        segment = frames[i:n]
        last = segment[-1]
        estimate = r["score"]
        if touchdown is not None:
            actual = (last[4], last[5])
            error = abs(g[0] - actual[0])
            vert = abs(g[1] - actual[1])
            on = bool(vert < 0.38 and edge[0] - 0.3 <= actual[0] <= edge[1] + 0.3)
            tag = (
                "arrived"
                if on
                else "hit_before_landing"
                if sum(f[0] for f in segment) > 0
                else "ceiling"
                if any(f[7] for f in segment)
                else "wall"
                if any(f[8] for f in segment)
                else "different_surface"
            )
        else:
            actual = error = vert = None
            on = False
            tag = "not_launched" if departure is None else "unknown_landing"
        future = [] if touchdown is None else frames[n : n + 90]
        cost = sum(f[0] for f in future)
        progress = any(f[1] or f[2] for f in future)
        advance = (
            None
            if len(future) < 90
            else bool(
                not cost
                and future[-1][3] > 0
                and progress
                and on
                and not any(v[0] for v in segment)
            )
        )
        rows.append(
            dict(
                phase=label,
                id=index,
                room=t["map"],
                assignment=t["status"],
                **r,
                touchdown=touchdown,
                xyr=actual,
                x_error=error,
                y_error=vert,
                reached=on,
                description=tag,
                hurt=sum(f[0] for f in segment),
                bursts=sum(f[6] for f in segment),
                ceiling=any(f[7] for f in segment),
                wall=any(f[8] for f in segment),
                airjump=any(f[9] for f in segment),
                after=len(future),
                loss90=cost,
                advance=advance,
            )
        )
    return rows, dict(
        phase=label,
        id=index,
        arm=t["arm"],
        room=t["map"],
        frames=len(frames),
        throw=len(motions["throw"]),
        impacts=len(motions["skill"]),
        skill_damage=sum(v[2] for v in motions["skill"]),
        flying=len(starts),
    )


def run(target):
    path = LOG / "transfer" / target
    path.mkdir(exist_ok=False, parents=True)
    rows = []
    attacks = []
    for n in ("park01", "park02", "cast01", "dev01"):
        for t in runs(n):
            assert read(lockfile(n))["kind"] != "gate"
            data, damage = study(n, t["id"])
            rows.extend(data)
            attacks.append(damage)
    summary = []
    for k, subset in group(rows, "phase", "policy"):
        rate = int(sum(v["reached"] for v in subset))
        n = len(subset)
        follow = sum(v["advance"] is not None for v in subset)
        hits = sum(v["advance"] == True for v in subset)
        summary.append(
            k
            | dict(
                requests=n,
                landed=rate,
                eligible=follow,
                safe_go=hits,
                short=n - follow,
                hurt=sum(v["hurt"] for v in subset),
                loss90=sum(v["loss90"] for v in subset),
                wall=sum(v["wall"] for v in subset),
                ceiling=sum(v["ceiling"] for v in subset),
            )
        )
    csvout(path / "summary.csv", summary)
    csvout(path / "skill.csv", attacks)
    csvout(path / "landings.csv", [{a: b for a, b in row.items() if a != "local"} for row in rows])
    with gzip.open(path / "scenarios.jsonl.gz", "xt", encoding="utf8") as h:
        for row in rows:
            # Separate online inputs from post hoc supervision.
            x, y = row["start"]
            obs = {k: row[k] for k in ["direction", "feature", "ready", "local", "opportunity"]}
            obs["relative"] = [row["goal"][0] - x, row["goal"][1] - y]
            outcome = {k: row[k] for k in ("description", "reached", "advance", "loss90", "hurt")}
            h.write(
                typed(
                    dict(
                        split="diagnostic_only",
                        ref=[row["phase"], row["id"], row["t"]],
                        inputs=obs,
                        evaluation=outcome,
                    )
                )
                + "\n"
            )
    print("Gate-free retrospective", len(attacks), "episodes", len(rows), "flight attempts")
    for item in summary:
        print(item)


if __name__ == "__main__":
    run(sys.argv[1])
