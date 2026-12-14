"""One self-contained geometric timeline per archive, no client assets."""

from common52 import *
from audit52 import danger
import html


def frame(f):
    wind, line = danger(f)
    actors = []
    for i, o in enumerate(f["actors"]):
        damaged = f.get("dealt", [0] * len(f["actors"]))[i]
        actors.append(
            [
                round(float(o["x"]), 3),
                int(o["hp"]),
                int(o["face"]),
                o["phase"],
                int(i in line),
                int(damaged),
            ]
            if o
            else None
        )
    return [
        round(float(f["x"]), 3),
        int(f["hp"]),
        int(f["face"]),
        int(f["cd"]),
        int(f.get("safe", 0)),
        int(f.get("code", 0)),
        str(f["mode"]),
        int(f.get("focus", -1)),
        int(f.get("other", -1)),
        list(f.get("casts", [])),
        int(f.get("loss", 0)),
        f.get("killed", []),
        actors,
        int(f.get("cast", 0)),
        [
            f"{name} {int(h)} HP"
            for k, seq, h, evade, immune, name in f.get("contacts", [])
            if k < 0 and h
        ],
        list(f.get("ext_cast", [])),
    ]


def compact(tape):
    if tape is None:
        return []
    return [frame(tape["initial"])] + [frame(f) for f in tape["frames"]]


def bundle(phase, t, real, sim, score):
    live = compact(real)
    events = []
    for i, f in enumerate(live):
        if all(a and a[4] for a in f[12][:3]) and (
            i == 0 or not all(a and a[4] for a in live[i - 1][12][:3])
        ):
            events.append([i, "三方覆盖"])
        if f[10]:
            events.append([i, "受伤 −" + str(f[10])])
        if f[11]:
            events.append([i, "死亡 " + ",".join(chr(65 + j) for j in f[11])])
        if f[9]:
            events.append([i, "出招 " + ",".join(chr(65 + j) for j in f[9])])
    flags = []
    for k in [
        "strict",
        "four_plus",
        "third_contact",
        "third_hurt",
        "external_hit",
        "first_other",
        "all_cast",
    ]:
        if score.get(k):
            flags.append(k)
    if not score["valid"]:
        flags.append("invalid")
    if score.get("loss"):
        flags.append("loss")
    return dict(
        phase=phase,
        id=t["id"],
        arm=t["arm"],
        name=t["name"],
        room=t["map"],
        rep=t["rep"],
        lead=t["lead"],
        status=t["status"],
        tags=flags,
        events=events,
        live=live,
        sim=compact(sim),
        prefix=t.get("prefix_loss"),
        initial=score.get("first_hurt") or next((i for i, z in events if z == "三方覆盖"), 0),
    )


def viewer(out, rows):
    template = (ROOT / "calibration/v52/view52.html").read_text(encoding="utf8")
    data = json.dumps(
        rows, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=lambda v: v.item()
    ).replace("</", "<\\/")
    (out / "replay.html").write_text(
        template.replace("/*DATA*/", data), encoding="utf8", newline="\n"
    )
