"""Counterfactual alerts only. No change is counted as an avoided hit."""

from basech import *
from types import SimpleNamespace
from collections import deque, Counter
from journey import view, observed
from control_replay import hide
from terrain import Graph
from projected_cast import avoid, lane
from ch1_stride import Continuity
from arena_lab import read_zone
from chapter import guard


def check(n, i, room):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert sha(f) == v["sha256"] and v["status"] not in ("technical", "active")
    z = next(a for a in v["regions"] if a["room"] == room)
    g = Graph()
    who = SimpleNamespace(
        stride=Continuity(),
        g=g,
        envelope=z["kind"],
        surface_monitor=None,
        options=read(CONF / "interventions.json"),
    )
    sequence = []
    shots = {}
    memory = deque(maxlen=65)
    hits = []
    decisions = Counter()
    for step, raw, d, e in read_zone(f, z):
        t = step - 1
        s = view(hide(raw))
        for p in s["orbs"]:
            shots[p["id"]] = p["name"]
        g.trace(s, t)
        if d["t"] == t:
            g.update(s, t)
            if d["task"] in ("fight", "wave", "explore"):
                intent = (
                    d["code"],
                    d.get("defense", "none"),
                    d.get("eta", 0),
                    d.get("impact", False),
                )
                prior = observed(s)
                proposal = avoid(prior, t, d, who, intent)
                later = lane(prior, t, d, who, proposal) or proposal
                guard(later[0])
                if later[0] != intent[0]:
                    keys = (d.get("linecast") or {}).get("shot") or []
                    if d.get("cold_lane"):
                        keys = [p["id"] for p in s["orbs"] if p["name"].startswith("IceCaerleon")]
                    event = dict(t=t, from_cmd=d["code"], to=later[0], reason=later[1], shots=keys)
                    decisions[later[1]] += 1
                    memory.append(event)
                    sequence.append(event)
        for h in e["ledger"]["contacts"]:
            key = h["shot"]
            if (
                shots.get(key, "").startswith(
                    (
                        "CaerleonLowClassWizardProjectile",
                        "Mage_FireBall",
                        "Mage_WorldOnFire",
                        "IceCaerleon",
                        "LionStatueProjectile",
                        "ArcherStatueProjectile",
                        "GoldmaneArcherArrow",
                        "CaerleonArcherArrow",
                    )
                )
                and h["damage"]
            ):
                before = [r for r in memory if key in r["shots"] and 1 <= step - r["t"] <= 42]
                hits.append(
                    dict(t=step, id=key, hp=h["damage"], leads=[step - r["t"] for r in before])
                )
        who.stride.receipt(view(hide(e["state"])), step, e)
    print(
        n,
        i,
        room,
        len(hits),
        sum(float(q["hp"]) for q in hits),
        sum(bool(q["leads"]) for q in hits),
        decisions,
    )
    return dict(cases=hits, proposals=sequence, raw=sha(f))


if __name__ == "__main__":
    out = LOG / "regression" / sys.argv[1]
    out.mkdir(parents=True, exist_ok=False)
    seal(
        out / "files.json",
        manifest(
            [
                BASE / "projected_cast.py",
                BASE / "cast_validation.py",
                BASE / "disc_path.py",
                BASE / "kinematic_line.py",
                CONF / "accel01.json",
                CONF / "interventions.json",
            ]
        ),
    )
    for case in sys.argv[2:]:
        n, i, r = case.split("/")
        seal(out / (case.replace("/", "-") + ".json"), check(n, int(i), int(r)))
