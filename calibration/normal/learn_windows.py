"""Build an additive, observation-derived prior library. Separate
forecast coverage from actual evasions or HP lost. No roster feature in use.
"""

from basech import *
from defensive import predictions
from control55 import observed
from collections import Counter, defaultdict, deque


def build(dest):
    folder = LOG / "timings/rhythms01"
    spec = read(CONF / "phasepriors.json")["profiles"]
    data = list(csvread(folder / "phases.csv"))
    leads = defaultdict(list)
    family = Counter()
    for r in data:
        family[r["tag"]] += int(r["n"])
    for r in data:
        k = r["tag"]
        n = int(r["n"])
        if k in spec or k.startswith(("Leiana", "AwakenLeiana", "Yggdrasil")):
            continue
        if int(r["support"]) < 2 or n < 4 and not (n >= 2 and family[k] >= 10):
            continue
        if float(r["cost"]) <= 0:
            continue
        r90 = float(r["radius"])
        h90 = float(r["height"])
        if h90 > 3 or r90 > 9:
            continue
        positional = int(r["back"]) / n >= 0.13
        leads[k].append(
            dict(
                rate=float(r["rate"]),
                first=int(r["first"]),
                last=int(r["last"]),
                radius=round(min(8.21, r90 + 0.51), 3),
                height=round(min(2.55, max(0.87, h90 + 0.46)), 3),
                n=n,
                cost=float(r["cost"]),
                positional=positional,
            )
        )
    for tag in leads:
        leads[tag].sort(key=lambda u: u["first"])
    seal(
        CONF / dest,
        dict(
            profiles=leads,
            origin=sha(folder / "phases.csv"),
            method="direct actor contact clusters, support >= 2 recordings, 4 instances or >= 2 within a supported clip. Legacy windows unchanged.",
        ),
    )
    return leads


def coverage(v, f, old, update):
    mem = deque(maxlen=96)
    stats = Counter()
    scenes = {q["room"] for q in v["regions"] if q["kind"] == "combat"}
    prior = None
    t = 0
    assert sha(f) == v["sha256"]
    with gzip.open(f, "rb") as fp:
        for line in fp:
            if line.startswith(b'{"kind":"frame"'):
                t += 1
                prior = line
                if b'"contacts":[{' not in line:
                    continue
                e = json.loads(line)
                s = e["state"]
                if s["room"] not in scenes:
                    continue
                for q in e["ledger"]["contacts"]:
                    if not (q["damage"] or q["evaded"] or q["absorbed"]) or q["shot"]:
                        continue
                    stats["any"] += 1
                    stats["hp"] += q["damage"]
                    for label in ("prior", "added"):
                        if any(
                            label == key
                            and r == s["room"]
                            and w["actor"] == q["uid"]
                            and 4 <= t - at <= 19
                            and abs(at + w["eta"] - t) <= 5
                            for key, r, at, w in mem
                        ):
                            stats[label + "_hits"] += 1
                            stats[label + "_exposed"] += q["damage"]
            elif line.startswith(b'{"kind":"decision"') and prior:
                d = json.loads(line)
                if d["task"] != "fight":
                    continue
                s = json.loads(prior)["state"]
                if s["room"] not in scenes:
                    continue
                for title, spec in (("prior", old), ("added", update)):
                    for warning in predictions(observed(s), spec):
                        if warning["eta"] <= 19:
                            stats[title + "_signals"] += 1
                            mem.append((title, s["room"], t, warning))
    return stats


if __name__ == "__main__":
    key = sys.argv[1]
    old = read(CONF / "phasepriors.json")["profiles"]
    learned = build(key + ".json")
    print("fixed", sorted(learned), flush=True)
    group = LOG / "timings" / key
    group.mkdir(exist_ok=False, parents=True)
    seal(
        group / "plan.json",
        dict(
            derived=sha(CONF / (key + ".json")),
            old=sha(CONF / "phasepriors.json"),
            code=sha(Path(__file__)),
            ablation="historical developer split plus post-training development. No effect computed from proposals.",
        ),
    )
    cast = read(LOG / "cast/cast02/summary.json")
    pairs = [(q["n"], q["i"]) for q in cast if q["n"].startswith("n") and q["fold"] == 1]
    for name in sys.argv[2:]:
        pairs += [(name, q["id"]) for q in runs(name) if q["status"] != "technical"]
    summary = []
    for n, i in pairs:
        v = runs(n)[i]
        result = dict(coverage(v, batch(n) / v["file"], old, learned))
        print(n, i, result, flush=True)
        summary.append(dict(name=n, id=i, raw=v["sha256"], result=result))
    seal(group / "coverage.json", summary)
