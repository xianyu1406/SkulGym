"""Compare only predictions on identical observed trajectories. The policies
cannot change the recorded state, so savings and wins are not inferred."""

from basech import *
from duel import Duel
from chapter import view, control
from collections import deque, Counter


def analyze(name, i):
    trial = runs(name, False)[i]
    f = batch(name) / trial["file"]
    assert sha(f) == trial["sha256"]
    room = next(z for z in trial["regions"] if "AwakenLeiana" in z["actor_types"])
    models = [Duel(False), Duel(True)]
    prior = None
    history = deque(maxlen=35)
    times = []
    armed = []
    events = Counter()
    t = 0
    with gzip.open(f, "rb") as g:
        for line in g:
            if line.startswith(b'{"kind":"decision"'):
                if prior is None or not control(prior):
                    continue
                s = view(prior)
                for index, optimizer in enumerate(models):
                    q = optimizer.plan(s, t, None)
                    if not q:
                        continue
                    for msg in q["warning"]:
                        h = (index, t, msg["uid"], msg["role"], msg["eta"])
                        history.append(h)
                        if msg["eta"] <= 9:
                            armed.append(h)
                    if 6 <= q["code"] <= 8:
                        events[index] += 1
                continue
            if not line.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if t < room["start"]:
                continue
            if t > room["end"]:
                break
            row = json.loads(line)
            s = row["state"]
            if prior is not None and s["bossKills"] > prior["bossKills"]:
                if any(
                    h["kind"] == "death"
                    and h["src"]
                    in [a["uid"] for a in entities(prior) if a["kind"] == "AwakenLeiana"]
                    for h in s["events"]
                ):
                    break
            for contact in row["ledger"]["contacts"]:
                if not (contact["damage"] or contact["evaded"] or contact["absorbed"]):
                    continue
                tag = next(
                    (
                        r["clip"]
                        for r in s["events"]
                        if r["kind"] == "health"
                        and r["src"] == contact["uid"]
                        and r["dst"] == s["playerId"]
                        and r["move"] == contact["move"]
                    ),
                    "",
                )
                if tag == "Die":
                    continue
                r = dict(
                    batch=name,
                    i=i,
                    t=t,
                    source=contact["uid"],
                    clip=tag,
                    loss=contact["damage"],
                    prevented=int(contact["evaded"]),
                    barrier=contact["absorbed"],
                )
                for variant in (0, 1):
                    candidates = [
                        h
                        for h in history
                        if h[0] == variant and h[2] == contact["uid"] and 4 <= t - h[1] <= 22
                    ]
                    best = min(candidates, key=lambda a: abs(t - a[1] - a[4]), default=None)
                    r[f"error{variant}"] = best[1] + best[4] - t if best else None
                    r[f"hit{variant}"] = int(bool(best and abs(best[1] + best[4] - t) <= 4))
                    r[f"role{variant}"] = best[3] if best else None
                times.append(r)
            prior = s
    report = []
    for role in (
        "all",
        "TwinMeteor_Attack",
        "Rush_End",
        "Meteor_Ground_Landing",
        "DimensionPierce_Attack",
    ):
        subset = [r for r in times if role == "all" or r["clip"] == role]
        if not subset:
            continue
        report.append(
            dict(
                batch=name,
                i=i,
                role=role,
                total=len(subset),
                old=sum(r["hit0"] for r in subset),
                candidate=sum(r["hit1"] for r in subset),
                actual=sum(r["loss"] for r in subset),
            )
        )
    return times, report, events


def work(label, refs):
    out = LOG / "duels" / label
    out.mkdir(exist_ok=False, parents=True)
    seal(
        out / "protocol.json",
        dict(
            records=refs,
            code=manifest([BASE / "duel.py", Path(__file__)]),
            metric="any warning from the actual source, issued 4..22 frames before contact, absolute timing error <=4; historical decisions only, excluding post-death burst; no credit for performance or replay wins",
        ),
    )
    result = []
    allrows = []
    for ref in refs:
        n, i = ref.split("/")
        cases, stats, calls = analyze(n, int(i))
        print(n, stats, calls, flush=True)
        result.extend(stats)
        allrows.extend(cases)
    csvout(out / "event_times.csv", allrows)
    csvout(out / "summary.csv", result)
    seal(out / "scores.json", result)


if __name__ == "__main__":
    work(sys.argv[1], sys.argv[2:])
