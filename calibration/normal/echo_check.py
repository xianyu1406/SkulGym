"""Compare telegraph interpretations to real contacts on fixed observations."""

from basech import *
from arena_lab import read_zone
from caster_echo import Echo
from terrain import Graph
from ch1_stride import Continuity
from journey import view, observed
from control_replay import hide
from collections import deque, Counter
from types import SimpleNamespace as T
from chapter import guard


def evaluate(spec, folder):
    n, i, r = spec.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert v["status"] not in ("technical", "active") and sha(f) == v["sha256"]
    z = next(k for k in v["regions"] if k["room"] == int(r))
    a = T(g=Graph(), stride=Continuity())
    net = Echo()
    history = deque(maxlen=21)
    count = Counter()
    items = []
    for step, raw, d, e in read_zone(f, z):
        t = step - 1
        u = view(hide(raw))
        s = observed(u)
        a.g.trace(u, t)
        if d["t"] == t and d["task"] == "fight":
            a.g.update(s, t)
            prior = (d["code"], d.get("defense", "none"), d.get("eta", 0), d.get("impact", False))
            warnings = net.warnings(s, t)
            option = net.choose(s, t, d.copy(), a, prior)
            changed = bool(option and option[0] != d["code"])
            if changed:
                guard(option[0])
                count[option[1]] += 1
            history.append((t, warnings, changed))
        seen = {p["uid"]: p for p in entities(s)}
        for k in e["ledger"]["contacts"]:
            actor = seen.get(k["uid"])
            if not actor or actor["clip"] not in ("Attack4(re)", "Attack3(Ready)"):
                continue
            if not (k["damage"] or k["absorbed"] or k["evaded"]):
                continue
            lead = [
                (step - j, v["due"], acted)
                for j, signals, acted in history
                for v in signals
                if v["uid"] == k["uid"] and 1 <= step - j <= 24
            ]
            items.append(
                dict(
                    t=step,
                    loss=k["damage"],
                    absorbed=k["absorbed"],
                    evaded=k["evaded"],
                    kind=k["channel"],
                    clip=actor["clip"],
                    hints=lead,
                    early=any(a >= 3 for a, b, c in lead),
                    changed=any(a >= 3 and c for a, b, c in lead),
                )
            )
        post = view(hide(e["state"]))
        net.observe(observed(post), step)
        a.stride.receipt(post, step, e)
    seal(
        folder / (spec.replace("/", "-") + ".json"),
        dict(episodes=v["sha256"], events=items, actions=count),
    )
    hits = [r for r in items if r["loss"] > 0]
    print(
        spec,
        len(hits),
        sum(v["early"] for v in hits),
        sum(v["changed"] for v in hits),
        count,
        flush=True,
    )


if __name__ == "__main__":
    folder = LOG / "regression" / sys.argv[1]
    folder.mkdir(exist_ok=False, parents=True)
    seal(
        folder / "manifest.json",
        manifest([Path(__file__), BASE / "caster_echo.py", BASE / "journey.py"]),
    )
    for case in sys.argv[2:]:
        evaluate(case, folder)
