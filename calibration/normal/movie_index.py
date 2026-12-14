"""Offline HTML controller and verified clip selection for real rendered MP4s.
All markers are taken from the same episode. The video pixels are never overlaid.
"""

from basech import *
from movie_review import excerpt
from proof import judge
from collections import Counter

ROLE = {
    "boss": "关底",
    "mid": "冒险者",
    "special": "交互",
    "reward": "奖励",
    "combat": "战斗",
    "entrance": "起点",
    "shop": "商店",
    "unknown": "未归类",
}


def collect(name, trial, tag):
    t = runs(name)[trial]
    home = LOG / "movies" / name
    validation = read(home / f"{trial:04d}-{tag}.json")
    video = home / f"{trial:04d}.mp4"
    raw = batch(name) / t["file"]
    assert not validation["flags"] and validation["decoded"] == t["frames"]
    assert sha(video) == validation["frame_log"]["sha256"]
    assert sha(raw) == validation["ledger"] == t["sha256"]
    audit = read(LOG / "results" / name / "audit.json")[trial]
    assert audit["raw"] == t["sha256"]
    rooms = []
    events = []
    arena = 0
    hp = []
    gear = []
    time = 0
    loss = 0.0
    recovery = 0.0
    shield = 0.0
    old = None
    state0 = None
    for q in t["regions"]:
        chamber = q["room"]
        stage = int(q["chapter"].replace("Chapter", ""))
        name0 = q["map"].replace("(Clone)", "")
        kind = q["kind"]
        label = f"第 {stage} 章 · 第 {chamber} 房 · {ROLE.get(kind, kind)} · {name0}"
        rooms.append([q["start"], label, stage, kind, max(q["entry"]["cap"], q["last"]["cap"])])
        events.append([q["start"], "所有房间", label, stage != arena or kind in ("mid", "shop")])
        if kind == "boss":
            events.append([q["start"], "首领", "第 " + str(stage) + " 章关底", True])
        arena = stage
    for v in stream(raw):
        if v["kind"] not in ("spawn", "frame"):
            continue
        s = v["state"]
        if v["kind"] == "frame":
            time += 1
            q = v["ledger"]
            if q["damage"]:
                events.append([time, "受伤", "损失 " + str(round(q["damage"], 2)) + " HP", False])
            if q["heal"]:
                events.append([time, "恢复", "恢复 " + str(round(q["heal"], 2)) + " HP", False])
            if s["gold"] < old["gold"]:
                events.append(
                    [time, "购物与拾取", "支付 " + str(old["gold"] - s["gold"]) + " 金币", False]
                )
            if s["items"] != old["items"]:
                for item in (Counter(s["items"]) - Counter(old["items"])).elements():
                    events.append([time, "购物与拾取", "入袋或形态变化 · " + item, False])
            if s["essence"] != old["essence"]:
                events.append([time, "购物与拾取", "精髓 · " + s["essence"], False])
            if s["bossKills"] > old["bossKills"]:
                events.append([time, "首领", "首领计数变为 " + str(s["bossKills"]), True])
            if s.get("outcome"):
                events.append([time, "首领", "客户端结果 · " + s["outcome"], True])
            loss += q["damage"]
            recovery += q["heal"]
            shield += q["shield"]
        h = [s["hp"], s["maxHp"], loss, recovery, shield]
        if not hp or hp[-1][1:] != h:
            hp.append([time, *h])
        b = [s["gold"], s["items"], s["essence"]]
        if not gear or b != gear[-1][1:]:
            gear.append([time, *b])
        old = s
    for z in audit["records"]:
        for a in z["actors"]:
            if a["name"].startswith(("Leiana", "Yggdrasil")):
                events.append([a["start"], "首领", "出现 · " + a["name"], True])
                if a["killed"]:
                    events.append([a["killed"], "首领", "死亡回执 · " + a["name"], True])
    assert (
        time == t["frames"]
        and abs(loss - audit["life"]["loss"]) < 0.001
        and abs(recovery - audit["life"]["heal"]) < 0.001
    )
    events.append([time, "所有房间", "末帧 · " + t["status"], True])
    events.sort(key=lambda a: a[0])
    label = dict(
        technical="技术中断 · 未通过",
        dead="角色阵亡",
        combat_timeout="房间超时",
        mid_timeout="冒险者场景超时",
        one_room_probe_only="录制验收・首场测试",
    ).get(t["status"], t["status"])
    packet = dict(
        title="普通模式 · 实机录像",
        description=label,
        batch=name,
        trial=trial,
        video=video.name,
        ticks=t["frames"],
        movieHash=sha(video),
        traceHash=sha(raw),
        rooms=rooms,
        hp=hp,
        gear=gear,
        events=events,
    )
    return packet, audit


def write_page(home, stem, packet):
    template = BASE / "realplayer.html"
    text = template.read_text(encoding="utf8")
    assert text.count("/* RECORD */") == 1
    text = text.replace("/* RECORD */", typed(packet).replace("<", "\\u003c"))
    dst = home / (stem + ".html")
    with dst.open("x", encoding="utf8") as f:
        f.write(text)
    print(dst, dst.stat().st_size, len(packet["events"]))
    return dst


def index(name, i, tag):
    packet, audit = collect(name, i, tag)
    home = LOG / "movies" / name
    write_page(home, f"{i:04d}", packet)


def chapter_two(name, i, tag):
    packet, raw = collect(name, i, tag)
    verified = judge(raw)
    assert not verified["issues"] and all(s["status"] == "passed" for s in verified["stages"][:2])
    assert raw["entries"][2]["ready"] and raw["entries"][2]["chapter"] == "Chapter3"
    review = read(LOG / "recomputed" / name / f"redact-{i}.json")
    assert review["entire"] and review["source"] == packet["traceHash"]
    begin = next(
        u["first"]
        for u in raw["records"]
        if u["chapter"] == "Chapter2" and any(q["name"].startswith("Leiana") for q in u["actors"])
    )
    end = min(raw["frames"], raw["entries"][2]["ready"] + 120)
    home = LOG / "movies" / name
    src = home / packet["video"]
    clips = []
    for label, first in [
        ("opening", 1),
        ("chapter2", max(1, raw["entries"][1]["t"] - 60)),
        ("sisters", max(1, begin - 180)),
    ]:
        dst = home / f"{i:04d}-{label}.mp4"
        pos = excerpt(src, first, end, dst)
        clips.append(dict(file=dst.name, start=pos, last=end, sha=sha(dst)))
    seal(
        home / f"{i:04d}-chapter2.json",
        dict(
            sources=[packet["movieHash"], packet["traceHash"]],
            trial=i,
            evidence=verified["stages"][:2],
            chapter3=raw["entries"][2],
            clips=clips,
        ),
    )
    print("CHAPTER2", name, i, begin, end, clips)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("i", type=int)
    p.add_argument("--tag", default="validation")
    p.add_argument("--two", action="store_true")
    a = p.parse_args()
    (chapter_two if a.two else index)(a.name, a.i, a.tag)
