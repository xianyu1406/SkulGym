"""Estimate where a measured local model is usable. Only development maps.
Post-action labels are produced offline. Online features contain no trial metadata.
"""

from basech import *
from inspectch import sample, framegroup
from concurrent.futures import ProcessPoolExecutor
from statistics import median
from ledger56 import account
from grade import mask

CURVE = np.array(read(ROOT / "configs/v2/motion.json")["dash_curve"]) * 1e-6
V = math.sqrt(200.0)
G = 40 / 60


def step_y(v, start=False):
    return max(-25, (V if start else v) - G)


def after_bounce(age):
    return max(0, 6.85 - 0.37037 * age) if 1 <= age <= 18 else 0.0


def touchdown_value(fall, after):
    return abs(fall - after)


def series(job):
    family, name, i, mode = job
    intervals = []
    start = None
    frames = []
    windows = []
    metrics = defaultdict(list)
    previous_hit = last_launch = last_burst = last_injury = -900
    origin = None
    recent_stand = None
    last_ground = None
    ground_history = set()
    arrival = None
    history = {}
    sites = []
    dur = 0
    angle = 1
    move_t = -2000
    lock = -2000
    cast = None
    air = None
    risk = None
    cd = 0
    last_h = None
    j = 0
    for t, s, d, e in sample(name, i, PREV if mode == "prior" else None):
        if e["transition"] or s["map"] != family + "(Clone)":
            break
        j += 1
        z = e["state"]
        key = e["key"]
        val = (s["footX"], s["footY"])
        new = (z["footX"], z["footY"])
        if t == 0:
            origin = val
        x, y = val
        xx, yy = new
        push = int(bool(s["held"] & 2)) - int(bool(s["held"] & 1))
        direction = int(bool(z["held"] & 2)) - int(bool(z["held"] & 1))
        u = e["ledger"]
        dy = yy - y
        dx = xx - x
        jump = 3 <= key <= 5
        dash = 6 <= key <= 8
        drop = key == 96
        g = s["grounded"]
        a = z["grounded"]
        clip = s["motionClip"] or ""
        pulse = bool(z["vy"] > 16 and s["vy"] < 16)
        valid = bool(not s["blocked"] and not z["blocked"] and z["dt"] > 0.016)
        if pulse:
            last_burst = t
        if e["dash"]:
            if t - last_launch < 25:
                metrics["double_dash_start"].append(t - last_launch)
            last_launch = t
            angle = z["facing"]
        if e["player_cast"]:
            metrics["actual_cast"].append(int(e["dealt"] > 0))
            cast = t
        if u["damage"]:
            last_injury = t
            for h in u["contacts"]:
                if h["damage"] > 0:
                    sites.append((xx, yy, h["uid"], t))
        if s["grounded"] and not a:
            nearby = sorted(
                (abs(pt - x), kind)
                for pt, v, kind in framegroup(s)
                if abs(v - y) < 0.21 and kind > 0
            )
            what = nearby[0][1] if nearby else 0
            air = dict(
                t=t,
                origin=x,
                height=y,
                ceiling=s["rays"][4] - s["bodyHeight"] / 2,
                local=what,
                health=s["hp"],
                ground=g,
                command=d["nav"],
                kind="impulse" if pulse else "jump" if jump else "drop" if drop else "walk",
                dx_aim=0,
                dy_aim=0,
                started_motion=clip,
                foes=s["enemyCount"],
                dash_cd=s["dashCd"],
                dash_ready=s["dashReady"],
                closest=min((abs(q["dx"]) + abs(q["dy"]) * 1.25 for q in entities(s)), default=30),
                action=key,
                head=False,
                air_jump=0,
                burst=0,
                contact=0,
                attack=0,
                off=0,
                ground_before=len(ground_history),
                launch_damage=0,
                predicted=0.0,
                stable=0,
                peak=y,
                seen_harm=bool(sites),
            )
            path = d.get("path") or {}
            aim = path.get("aim") or path.get("destination")
            if aim:
                air.update(dx_aim=aim[0] - x, dy_aim=aim[1] - y)
        if valid:
            if drop and g:
                metrics["drop_true" if dy < 0 else "drop_rise" if dy > 0.1 else "drop_lock"].append(
                    dy
                )
            if dash:
                metrics["dash_request_ready" if s["dashReady"] else "dash_request_cooldown"].append(
                    int(e["dash"])
                )
            if jump and not pulse:
                kind = (
                    "ground_jump"
                    if g
                    else "second_jump"
                    if s["airJumpCount"] == 0
                    else "spent_jump"
                )
                start = abs(z["vy"] - (V - G)) < 0.055 and not a
                metrics[kind + "_locked" if clip else kind].append(int(start))
                if start:
                    metrics["jump_velocity_abs"].append(abs(z["vy"] - (V - G)))
            if pulse:
                metrics["impulse_start"].append(z["vy"])
            if (
                not a
                and not g
                and not clip
                and not z["motionClip"]
                and not jump
                and not dash
                and not z["ceiling"]
                and t - last_injury > 24
                and not e["loss"]
            ):
                vv = step_y(s["vy"])
                if 0 < t - last_burst < 19:
                    metrics["impulse_dy_before"].append(abs(dy - vv / 60))
                    metrics["impulse_dy_after"].append(
                        abs(dy - (vv + after_bounce(t - last_burst)) / 60)
                    )
                else:
                    metrics["air_dy"].append(abs(dy - vv / 60))
                if not (z["wallLeft"] or z["wallRight"]):
                    metrics["free_dx"].append(abs(dx - direction / 12))
            if (
                t - last_launch < 24
                and (e["dash"] or clip == "Dash")
                and t - last_injury > 24
                and not (s["wallLeft"] or s["wallRight"] or z["wallLeft"] or z["wallRight"])
            ):
                metrics["dash_dx"].append(abs(dx - angle * CURVE[t - last_launch]))
                if not g and not a:
                    metrics["dash_air_dy"].append(abs(dy))
            if not a and not g and z["ceiling"]:
                metrics["ceiling"].append(z["vy"])
            if z["grounded"] and not g:
                metrics["landing_speed"].append(s["vy"])
            if t - last_injury <= 6:
                metrics["contact_dx"].append(abs(dx - direction / 12))
            if clip:
                metrics["motion_dx/" + clip].append(abs(dx))
        if air:
            air["head"] |= bool(z["ceiling"])
            air["air_jump"] += int(z["airJumpCount"] > s["airJumpCount"])
            air["burst"] += int(e["dash"])
            air["contact"] += int(bool(e["loss"]))
            air["attack"] += int(e["attack"])
            air["off"] += int(clip != "" and clip != "Dash")
            air["launch_damage"] += e["loss"]
            air["peak"] = max(air["peak"], yy)
            if a:
                air.update(
                    landed=t + 1,
                    duration=t + 1 - air["t"],
                    dx=xx - air["origin"],
                    dy=yy - air["height"],
                    landing_x=xx,
                    landing_y=yy,
                    left=s["airJumpCount"],
                    ready=z["dashReady"],
                    new_site=(round(xx / 1.5), round(yy)) not in ground_history,
                )
                intervals.append(air)
                air = None
        tile = (round(xx / 1.5), round(yy))
        frames.append(
            (
                t + 1,
                e["loss"],
                e["dealt"],
                int(a and tile not in ground_history),
                z["hp"],
                int(e["dash"]),
                int(jump),
            )
        )
        if a:
            ground_history.add(tile)
    for r in intervals:
        end = r["landed"]
        tail = frames[end : end + 90]
        early = len(tail) < 90
        progress = any(v[2] or v[3] for v in tail)
        harm = sum(v[1] for v in tail)
        outcome = (
            "unknown"
            if early
            else "fail"
            if harm or r["launch_damage"]
            else "safe"
            if progress
            else "idle"
        )
        r.update(
            panel=mode,
            room=family,
            phase=name,
            id=i,
            frames=len(tail),
            after_hp=harm,
            continues=progress,
            call=outcome,
        )
    return dict(metrics), intervals


def measure(names, folder):
    out = LOG / "calibration" / folder
    out.mkdir(exist_ok=False, parents=True)
    jobs = [
        (r["start"][:2], r["phase"], int(r["id"]), "prior")
        for r in csvread(PREV / "results/episodes.csv")
        if r["start"][:2] in DEV and r["need"] == "1"
    ]
    for n in names:
        for t in runs(n):
            if t["status"] in ("technical", "map_mismatch"):
                continue
            assert t["map"][:2] in DEV
            jobs.append((t["map"][:2], n, t["id"], "project"))
    seal(
        out / "config.json",
        dict(
            jobs=jobs,
            curve=sha(ROOT / "configs/v2/motion.json"),
            split="development layouts only, segmented by family",
            program=sha(Path(__file__)),
        ),
    )
    allm = defaultdict(list)
    air = []
    with ProcessPoolExecutor(max_workers=4) as workers:
        for (family, phase, i, mode), (metrics, intervals) in zip(jobs, workers.map(series, jobs)):
            for k, v in metrics.items():
                allm[family, k].extend(v)
                allm["all", k].extend(v)
            air.extend(intervals)
    total = []
    for (family, k), v in sorted(allm.items()):
        arr = np.asarray(v)
        record = dict(
            layout=family,
            measure=k,
            n=len(v),
            mu=float(np.mean(arr)),
            median=float(np.median(arr)),
            q95=float(np.quantile(arr, 0.95)),
            high=float(arr.max()),
        )
        total.append(record)
        if family == "all":
            print(k, len(v), round(record["mu"], 6), round(record["q95"], 6))
    print("flights", len(air), Counter(r["call"] for r in air))
    csvout(out / "calibration.csv", total)
    csvout(out / "air.csv", air)


if __name__ == "__main__":
    measure(sys.argv[2:], sys.argv[1])
