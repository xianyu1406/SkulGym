"""Study the visible freeze, cast and first/last projectile by source.
Analyses may not drive the policy or impute counterfactual damage.
"""

from basech import *
from inspectch import sample


def extract(n, i):
    trial = runs(n, False)[i]
    raw = batch(n) / trial["file"]
    assert sha(raw) == trial["sha256"]
    focus = next(a for a in trial["regions"] if a["chapter"] == "Chapter2" and a["mid"])
    casts = []
    table = {}
    with gzip.open(raw, "rb") as fp:
        t = 0
        for line in fp:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if t < focus["start"]:
                continue
            if t > focus["end"]:
                break
            row = json.loads(line)
            s = row["state"]
            for v in entities(s):
                key = v["uid"]
                projectiles = [
                    q
                    for q in s["orbs"]
                    if q["src"] == key and q["name"].startswith("Hunter_ArrowRain")
                ]
                if v["clip"] == "AttacKB_Loop":
                    if key not in table or t - table[key]["loop_end"] > 60:
                        a = dict(
                            batch=n,
                            i=i,
                            raw=trial["sha256"],
                            uid=key,
                            start=t,
                            x=v["x"],
                            face=v["face"],
                            player=s["footX"],
                            loop_end=t,
                            armed=None,
                            end_player=None,
                            first=None,
                            last=None,
                            xs={},
                            hits=[],
                            other=[],
                            damage=0,
                        )
                        table[key] = a
                        casts.append(a)
                    a = table[key]
                    a["loop_end"] = t
                    a["end_player"] = s["footX"]
                    a["face"] = v["face"]
                    a["x"] = v["x"]
                    if (v["age"] or 0) > 0.78 and not a["armed"]:
                        a["armed"] = [t, s["footX"], s["rays"][8], s["rays"][0]]
                if key not in table:
                    continue
                a = table[key]
                if projectiles:
                    if not a["first"]:
                        a["first"] = t
                        a["player_at_release"] = s["footX"]
                    a["last"] = t
                    for p in projectiles:
                        a["xs"].setdefault(str(p["id"]), p["x"])
                for h in row["ledger"]["contacts"]:
                    if h["uid"] != key:
                        continue
                    if str(h["shot"]) in a["xs"]:
                        a["hits"].append([t, h["damage"], h["absorbed"], h["evaded"], s["footX"]])
                        a["damage"] += h["damage"]
                    elif h["damage"] and t - a["loop_end"] < 240:
                        a["other"].append([t, h["damage"], h["channel"]])
    return casts


if __name__ == "__main__":
    tag = sys.argv[1]
    data = []
    for text in sys.argv[2:]:
        n, i = text.split("/")
        data += extract(n, int(i))
    p = LOG / "defense" / tag
    p.mkdir(parents=True, exist_ok=False)
    seal(p / "observations.json", data)
    for a in data:
        xx = list(a["xs"].values())
        if not xx:
            continue
        print(
            a["batch"],
            a["i"],
            a["start"],
            a["armed"],
            "dur",
            a["loop_end"] - a["start"],
            "P",
            *[round(a[k], 2) for k in ("player", "end_player", "player_at_release")],
            "S",
            round(a["x"], 2),
            a["face"],
            "arc",
            len(xx),
            round(min(xx), 2),
            round(max(xx), 2),
            round(sum(xx) / len(xx), 2),
            a["first"] - a["loop_end"],
            a["last"] - a["loop_end"],
            len(a["hits"]),
            a["damage"],
        )
