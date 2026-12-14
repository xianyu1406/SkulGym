"""Extract a view of real, time-stamped telemetry without game assets."""

from basech import *
from outledger import adjusted
from ledger56 import account
from grade import mask
from replay55 import digest_pose as digest55


def digest_pose(s):
    # Legacy display rounds all animation phases. Some shop and transition
    # entities have no active clock. Preserve each missing value as JSON null.
    missing = [i for i, v in enumerate(s["enemies"][10::13]) if v is None]
    if not missing:
        return digest55(s)
    values = list(s["enemies"])
    for i in missing:
        values[13 * i + 10] = 0.0
    pose = digest55(s | dict(enemies=values))
    for i in missing:
        pose[13][i][7] = None
    return pose


from concurrent.futures import ProcessPoolExecutor
import base64


def pack_frames(job):
    name, index = job
    t = runs(name)[index]
    raw = batch(name) / t["file"]
    assert sha(raw) == t["sha256"]
    meta = dict(
        batch=name,
        index=index,
        seed=t["seed"],
        arm=t["arm"],
        digest=t["sha256"],
        status=t["status"],
        segment=t.get("panel", ""),
        start=t.get("map", ""),
    )

    chapters = []
    roles = {
        "boss": "关底",
        "combat": "战斗",
        "mid": "冒险者",
        "shop": "商店",
        "unknown": "未分类",
        "reward": "奖励",
        "special": "通路",
        "entrance": "入口",
    }
    for z in t["regions"]:
        cap = z["chapter"].replace("Chapter", "第") + "章"
        label = roles.get(z["kind"], z["kind"])
        chapters.append(
            [z["start"], f"{cap} · 房间 {z['room']} · {label} · {z['map'].replace('(Clone)', '')}"]
        )
    control_times = {a["ready"] for a in t["arrivals"] if a["ready"] is not None}
    chapters.extend(
        [[a["ready"], a["chapter"] + " 恢复控制"] for a in t["arrivals"] if a["ready"] is not None]
    )
    chunks = []
    summary = []
    positions = []
    chunk_size = 3072

    def encoded(anything):
        return base64.b64encode(
            gzip.compress(typed(anything).encode(), compresslevel=5, mtime=0)
        ).decode()

    def flush():
        if timeline:
            chunks.append(encoded(timeline))
            timeline.clear()

    meta["waypoints"] = chapters
    timeline = []
    decisions = []
    events = []
    loss = gain = shield = overflow = 0.0
    seen = set()
    known = set()

    def record(s, f, tick):
        nonlocal seen, known, loss, gain, shield, overflow
        if f:
            a = f.get("ledger") or account(before, s)
            loss += a["damage"]
            gain += a["heal"]
            shield += a["shield"]
            overflow += a["overflow"]
            if a["damage"]:
                events.append((tick, "损血", a["damage"]))
            if a["shield"]:
                events.append((tick, "护盾", a["shield"]))
            if a["heal"]:
                events.append((tick, "生命增加", a["heal"]))
            if any(v["evaded"] for v in a["contacts"]):
                events.append((tick, "回避回执", s.get("hp")))
            if s["gold"] < before["gold"]:
                events.append((tick, "支付", before["gold"] - s["gold"]))
            if s["enemyIds"] and s["room"] == before["room"]:
                for v in entities(s):
                    if v["maxhp"] < 300 or v["kind"] == "Unspecified":
                        continue
                    prev = next((b for b in entities(before) if b["uid"] == v["uid"]), None)
                    if prev and v["hp"] >= v["maxhp"] - 0.01 and prev["hp"] <= 1.001:
                        events.append((tick, "生命池切换", v["hp"]))
            if f.get("deaths"):
                events.append((tick, "击杀回执", len(f["deaths"])))
            if f.get("arrived") or s.get("room") != before.get("room"):
                events.append((tick, "进房", s["map"]))
            if s.get("chapter") != before.get("chapter"):
                events.append((tick, "章节", s["chapter"]))
            if s.get("bossKills", 0) > before.get("bossKills", 0):
                events.append((tick, "首领计数", s["bossKills"]))
            if s["items"] != before["items"]:
                events.append((tick, "背包", len(s["items"])))
            if s["cleared"] and not before["cleared"]:
                events.append((tick, "波次结束", s["enemyCount"]))
            if s["dialogue"] != before.get("dialogue"):
                events.append((tick, "界面", int(s["dialogue"])))

            if s.get("outcome"):
                events.append((tick, "游戏结果", s["outcome"]))
                chapters.append([tick, "游戏结果 · " + s["outcome"]])
            if s["essence"] != before["essence"]:
                events.append((tick, "精髓", s["essence"]))
            if s["bossKills"] > before["bossKills"]:
                chapters.append([tick, "首领计数增加 · " + s["chapter"]])
            if tick in control_times:
                events.append((tick, "输入响应", s.get("held")))
            for c in a["contacts"]:
                if c["damage"] and c["uid"]:
                    tag = (s["room"], c["uid"])
                    if tag in seen:
                        events.append((tick, "同源重复", c["uid"]))
                    seen.add(tag)
            if not before["grounded"] and s["grounded"] and s["vy"] > 14:
                events.append((tick, "外力", s["vy"]))
        pts = digest_pose(s)
        # Preserve actual points and directions. Outside the player's sensor
        # area we draw no invented ground.
        terrain = pts[18]
        pts[18] = []
        detailed = bool(f)
        ev = (f or {}).get("ledger", {})
        extras = [
            s.get("room"),
            s.get("chapter"),
            s.get("shield"),
            s.get("maxHp"),
            round(s.get("vy", 0), 3),
            s.get("skill1Ready"),
            s.get("skill2Ready"),
            s.get("bossKills"),
            s.get("blocked"),
            s.get("dialogue"),
            s.get("frame"),
            s.get("unityFrame"),
            s.get("bodyHeight"),
        ]
        timeline.append(
            [
                pts,
                extras,
                len(decisions) - 1,
                (f or {}).get("key"),
                loss,
                gain,
                shield,
                overflow,
                sum(v[1] for v in adjusted(before, s)[0]) if f else 0,
                (f or {}).get("loss", ev.get("damage", 0)),
                ev.get("residual"),
                terrain,
                (f or {}).get("transition", False),
                [round(float(v), 3) for v in s.get("enemyBoxes", [])],
                [s.get("bones"), s.get("essence"), s.get("quartz")],
            ]
        )

        summary.append((s["hp"], s["room"], bool(ev.get("damage"))))
        if len(timeline) == chunk_size:
            flush()

    tick = 0
    before = None
    for r in stream(raw):
        if r["kind"] == "intro":
            continue
        if r["kind"] == "spawn":
            before = r["state"]
            record(before, None, 0)
        if r["kind"] == "decision":
            assert r["t"] == tick
            plan = r.get("path") or {}
            d = {
                k: r.get(k)
                for k in (
                    "t",
                    "task",
                    "nav",
                    "low",
                    "base",
                    "code",
                    "slot",
                    "stage",
                    "defense",
                    "risk_vote",
                    "rerank",
                    "flight",
                    "safety",
                    "context",
                    "warning",
                    "intercept",
                    "proactive",
                    "hull",
                    "option_mode",
                    "contact_net",
                    "commitment",
                    "guard_tail",
                    "passage",
                    "return_ledge",
                    "crossfire",
                    "invoked",
                    "inactive_fixtures",
                )
            }
            d["aim"] = plan.get("air_target") or plan.get("aim")
            d["goal"] = plan.get("destination")
            d["backup"] = plan.get("backup")
            d["route"] = [
                (q["mode"], q["at"], q["landing"][2])
                for q in plan.get("path", [])
                if isinstance(q, dict) and "mode" in q and "at" in q
            ]
            if d["flight"] and d["flight"]["t"] == tick:
                events.append((tick, "空中策略", d["flight"]["choice"]))
            if d["rerank"]:
                events.append((tick, "脱困", r.get("nav")))
            if d["code"] == 98:
                events.append((tick, "交互", d["task"]))
            if isinstance(d["code"], int) and 12 <= d["code"] <= 17:
                events.append((tick, "技能", d["code"]))
            if d["code"] == 11024:
                events.append((tick, "精髓尝试", d.get("invoked")))
            if d["defense"] in (
                "forecast_guard",
                "defer_cancel",
                "rise_over_overlap",
                "intercept_flash",
            ):
                if not decisions or decisions[-1].get("defense") != d["defense"]:
                    events.append((tick, "防御干预", d["defense"]))
            if d.get("passage") and (not decisions or not decisions[-1].get("passage")):
                events.append((tick, "通道探索", d["nav"]))
            if d.get("return_ledge") and (not decisions or not decisions[-1].get("return_ledge")):
                events.append((tick, "斜向起跳", d["nav"]))
            decisions.append({k: v for k, v in d.items() if v is not None and v != []})
        if r["kind"] == "frame":
            tick += 1
            s = r["state"]
            record(s, r, tick)
            before = s
    assert tick == t["frames"] and len(summary) == 1 + tick
    events.append((tick, "结束", t["status"]))
    chapters.append([tick, "末帧"])
    for pos, note, val in events:
        if note == "支付" or note == "交互" and val == "spoils":
            chapters.append([pos, "支付 " + str(val) if note == "支付" else "章末交互"])
    chapters.sort(key=lambda a: a[0])
    meta.update(ticks=tick, hp=before["hp"], loss=loss, heal=gain, shield=shield, overkill=overflow)

    flush()
    meta["stride"] = chunk_size
    meta["ending"] = t.get("ending")
    book = encoded(dict(decisions=decisions, events=events, curve=summary))
    return meta, {"head": book, "blocks": chunks}


def render(joblist, filename):
    out = LOG / "replay"
    out.mkdir(exist_ok=True)
    dst = out / (filename + ".html")
    assert not dst.exists()
    page = (BASE / "story.html").read_text("utf8")
    pre, post = page.split("/* EVIDENCE */")
    meta = []
    temp = dst.with_suffix(".part")
    with temp.open("x", encoding="utf8", newline="\n") as f:
        f.write(pre)
        f.write("const payloads=[\n")

        for job in joblist:
            info, blob = pack_frames(job)
            meta.append(info)
            f.write(typed(blob) + ",\n")
            print(job, len(blob["blocks"]), flush=True)
        f.write("];\nconst runs=" + typed(meta).replace("<", "\\u003c") + ";\n")
        f.write(post)
    temp.replace(dst)
    write(dst.with_suffix(".json"), dict(runs=meta, sha=sha(dst)))
    print(dst.name, len(meta), sum(v["ticks"] for v in meta), dst.stat().st_size)


def all_jobs(n):
    return [
        (n, x["id"])
        for x in runs(n)
        if x.get("frames") and x["status"] not in ("map_mismatch", "technical")
    ]


if __name__ == "__main__":
    jobs = []
    for label in sys.argv[2:]:
        if "/" in label:
            n, id = label.split("/")
            jobs.append((n, int(id)))
        else:
            jobs.extend(all_jobs(label))
    render(jobs, sys.argv[1])
