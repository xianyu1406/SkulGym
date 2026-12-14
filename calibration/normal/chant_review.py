"""Audit stationary multi-hit fields from observed casts.
The proposed controller receives the redacted state. Collider callbacks are
retrospective labels only; none are fed to it. A recorded contact is counted once.
"""

from basech import *
from journey import observed, view
from control_replay import hide
from collections import Counter, deque, defaultdict
from arena_lab import read_zone
from chapter import guard


def trial(src, save, method):
    n, i = src.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert v["status"] not in ("active", "technical") and sha(f) == v["sha256"]
    for z in v["regions"]:
        if z["kind"] != "mid":
            continue
        controller = method() if method else None
        spans = {}
        last = {}
        exposed = []
        labels = []
        inputs = []
        history = deque(maxlen=75)
        for step, raw, d, e in read_zone(f, z):
            t = step - 1
            s = observed(view(hide(raw)))
            after = observed(view(hide(e["state"])))
            if method and d.get("t") == t and d.get("task") == "fight":
                plan = dict(slot=d.get("slot"), task=d["task"])
                old = (d["code"], d.get("defense", "none"), d.get("eta", 0), d.get("impact", False))
                action = controller.propose(s, t, plan, old)
                if action and action[0] != old[0]:
                    guard(action[0])
                    token = dict(
                        t=t, code=action[0], type=action[1], prior=old[0], details=plan["chant"]
                    )
                    history.append(token)
                    inputs.append(token)
            if controller:
                controller.observe(s, after, step)
            for a in entities(after):
                uid = a["uid"]
                if a["clip"] != "Casting":
                    last.pop(uid, None)
                    continue
                if uid not in last:
                    last[uid] = step
                    spans[uid, step] = dict(
                        source=src,
                        room=z["room"],
                        uid=uid,
                        start=step,
                        before=s["footX"],
                        after=after["footX"],
                        caster=a["x"],
                        face=a["face"],
                        anchor_y=a["y"],
                        slope=0.0,
                        slope_n=0,
                        end=step,
                    )
                p = spans[uid, last[uid]]
                if step > p["start"] and a["age"] is not None and p.get("phase") is not None:
                    p["slope"] += a["age"] - p["phase"]
                    p["slope_n"] += 1
                p["phase"] = a["age"]
                p["end"] = step
            seen = set()
            for r in e["state"]["events"]:
                if r["kind"] != "sweep" or not r["hasBox"] or r["src"] == s["playerId"]:
                    continue
                l, b, rr, top = r["box"]
                if not (3.81 < rr - l < 4.17 and 0.35 < top - b < 0.68):
                    continue
                uid = r["src"]
                pos = round((l + rr) * 0.5, 3)
                if (uid, pos) in seen:
                    continue
                seen.add((uid, pos))
                tag = next((pair for pair in reversed(spans) if pair[0] == uid), None)
                q = spans.get(tag)
                if q is None:
                    continue
                exposed.append(
                    dict(
                        t=step,
                        actor=uid,
                        origin=q["start"],
                        dt=step - q["start"],
                        center=pos,
                        bottom=b,
                        top=top,
                    )
                )
                q.setdefault("first", step)
                q.update(latest=step, cx=pos, lower=b, upper=top)
                for h in e["ledger"]["contacts"]:
                    if h["uid"] != uid or h["channel"] != "Ranged" or h["shot"]:
                        continue
                    proposals = [
                        step - r["t"]
                        for r in history
                        if 1 <= step - r["t"] <= 40 and r["details"]["uid"] == uid
                    ]
                    labels.append(
                        dict(
                            t=step,
                            uid=uid,
                            delta=step - q["start"],
                            dx=s["footX"] - pos,
                            hp=h["damage"],
                            shield=h["absorbed"],
                            evade=int(h["evaded"]),
                            proposals=proposals,
                        )
                    )
        if spans or inputs:
            prefix = save / (src.replace("/", "-") + "-" + str(z["room"]))
            seal(
                prefix.with_suffix(".json"),
                dict(
                    sha=v["sha256"],
                    spans=list(spans.values()),
                    measures=exposed,
                    labels=labels,
                    inputs=inputs,
                ),
            )
            print(
                prefix.stem,
                len(spans),
                len(exposed),
                len(labels),
                round(sum(h["hp"] for h in labels), 2),
                sum(bool(h["proposals"]) for h in labels),
                Counter(q["type"] for q in inputs),
                flush=True,
            )


if __name__ == "__main__":
    method = None
    if "--predict" in sys.argv:
        from ground_chant import Chant

        method = Chant
    save = LOG / "regression" / sys.argv[1]
    save.mkdir(parents=True, exist_ok=False)
    seal(
        save / "files.json",
        manifest([Path(__file__)] + ([BASE / "ground_chant.py"] if method else [])),
    )
    for key in sys.argv[2:]:
        if not key.startswith("--"):
            trial(key, save, method)
