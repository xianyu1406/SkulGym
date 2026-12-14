"""Self-contained timeline. Only one trial needs decoding at a time."""

from common53 import *
from capture_audit53 import portable


def actor(f):
    return [
        [round(o["x"], 3), int(o["hp"]), int(o["face"]), o["phase"], int(o.get("hit", 0))]
        if o
        else None
        for o in f["actors"]
    ]


def frames(record):
    v = []
    for f in [record["start"], *record["frames"]]:
        a = f["arc"]
        v.append(
            [
                round(f["x"], 3),
                f["hp"],
                f["face"],
                f["cd"],
                int(f.get("safe", 0)),
                f.get("code", 0),
                f.get("focus", -1),
                f.get("other", -1),
                f.get("loss", 0),
                f.get("killed", []),
                actor(f),
                a["positions"],
                a["casters"],
                a["foot"],
                f.get("mode", ""),
                f.get("casts", []),
                int(f.get("cast", 0)),
            ]
        )
    return v


def eventlist(record):
    events = []
    for t in record["triggers"]:
        if t["tick"] > 0 and t["kind"] in ("start", "fire"):
            events.append([t["tick"], "齐射" if t["kind"] == "fire" else "远程前摇"])
    for j, f in enumerate(record["frames"], 1):
        if f["loss"]:
            names = ",".join(sorted(set(v[5] for v in f["contacts"] if v[2] > 0)))
            events.append([j, f"−{f['loss']:g} HP · " + names])
        if f["killed"]:
            events.append([j, "死亡 " + ",".join(chr(65 + k) for k in f["killed"])])
        if any(v[5] == "ForestKeeper" and v[3] for v in f["contacts"]):
            events.append([j, "弹体接触回避"])
    for c in record["decisions"]:
        if c["changed"]:
            events.append([c["t"], "改键"])
        if c["eta"]:
            events.append([c["t"], "预警 " + str(c["eta"])])
    return [list(v) for v in sorted(set(map(tuple, events)))]


def render(dest):
    template = (ROOT / "calibration/v53/view53.html").read_text(encoding="utf8")
    meta = {(q["phase"], int(q["id"])): q for q in csvread(dest / "episodes.csv")}
    a, b = template.split("/*PACKETS*/")
    sims = stream(dest / "sim.jsonl.gz")
    pending = next(sims, None)
    catalog = []
    with (dest / "replay.html").open("w", encoding="utf8", newline="\n") as f:
        f.write(a)
        for r in stream(dest / "live.jsonl.gz"):
            if r["phase"] not in ("exam", "supplement", "timing", "follow"):
                continue
            key = r["phase"], r["id"]
            q = meta[key]
            match = None
            if pending and (pending["phase"], pending["id"]) == key:
                match = pending
                pending = next(sims, None)
            tags = []
            for k, v in [
                ("keeper", "keeper"),
                ("warning", "orb_decisions"),
                ("change", "key_edits"),
                ("contact", "orb_contacts"),
                ("mixed", "mixed"),
                ("cooldown", "cooldown"),
                ("switch", "flight_at_switch"),
                ("loss", "loss"),
                ("dodge", "dodged"),
                ("strict", "strict"),
            ]:
                if float(q.get(v) or 0):
                    tags.append(k)
            events = eventlist(r)
            detail = dict(live=frames(r), decisions=r["decisions"], events=events, sim=match)
            entry = dict(
                phase=r["phase"],
                id=r["id"],
                arm=r["arm"],
                name=r["name"],
                seed=r["seed"],
                rep=r["rep"],
                lead=r["lead"],
                tags=tags,
                status=q["status"],
                loss=q["loss"],
                keeper=q.get("keeper"),
                first=int(
                    q.get("first_hurt") or next((c["t"] for c in r["decisions"] if c["eta"]), 0)
                ),
                count=len(r["ids"]),
                index=len(catalog),
            )
            catalog.append(entry)
            if len(catalog) > 1:
                f.write(",\n")
            f.write(json.dumps(portable(detail), ensure_ascii=False).replace("</", "<\\/"))
        assert pending is None
        f.write(b.replace("/*CATALOG*/", portable(catalog)))
    print("replay episodes", len(catalog))


if __name__ == "__main__":
    render(OUT / "results")
