"""Real discs, motion forecasts, receipt windows and alternative choices.
The offline choices expire with their observation. They are not played back.
"""

from basech import *
from ch1_stride import Continuity
from disc_path import DiscSearch
from chapter import guard
from journey import observed, view
from control_replay import hide
from terrain import Deck
from intervals import Hazards
from collections import Counter, deque
from types import SimpleNamespace


def assess(n, i):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert v["status"] not in ("technical", "active") and v["sha256"] == sha(f)
    records = []
    feedback = []
    memory = deque(maxlen=55)
    active = {}
    old = Counter()
    new = Counter()
    seq = 0
    stage = None
    before = None
    spans = [(r["start"], r["end"]) for r in v["regions"] if r["kind"] == "mid"]
    with gzip.open(f, "rb") as lines:
        for line in lines:
            if line.startswith(b'{"kind":"frame"'):
                seq += 1
                if not any(a <= seq <= b for a, b in spans):
                    before = None
                    continue
                e = json.loads(line)
                state = e["state"]
                if stage != state["room"]:
                    stage = state["room"]
                    ctl = DiscSearch()
                    tracks = Hazards()
                    actor = SimpleNamespace(stride=Continuity(), g=SimpleNamespace(current=None))
                    memory.clear()
                    active = {}
                before = view(hide(state))
                actor.stride.receipt(before, seq, e)
                tracks.tick(before, seq, e["ledger"])
                for uid, q in tracks.tracks.items():
                    active[uid] = dict(
                        first=seq - q["age"] + 1, inbound=q["inbound"], name=q["name"], age=q["age"]
                    )
                for q in e["ledger"]["contacts"]:
                    uid = q["shot"]
                    if uid not in active or not (q["damage"] or q["absorbed"] or q["evaded"]):
                        continue
                    alerts = [
                        m["t"] for m in memory if m["shot"] == uid and 1 <= seq - m["t"] <= 22
                    ]
                    choices = [
                        m
                        for m in memory
                        if m["shot"] == uid and 1 <= seq - m["t"] <= 22 and m["action"] is not None
                    ]
                    feedback.append(
                        active[uid]
                        | dict(
                            t=seq,
                            id=uid,
                            damage=q["damage"],
                            absorbed=q["absorbed"],
                            evaded=q["evaded"],
                            alert=alerts,
                            actions=choices,
                        )
                    )
                continue
            if not line.startswith(b'{"kind":"decision"') or before is None or not tracks.tracks:
                continue
            d = json.loads(line)
            t = d["t"]
            assert t == seq
            if d["task"] != "fight" or "intercept" not in d:
                continue
            actor.g.current = Deck(*d["site"]) if d.get("site") else None
            state = observed(before)
            plan = dict(base=d["base"])
            s = ctl.choose(state, t, plan, actor, tracks, d["intercept"])
            old[d.get("defense")] += 1
            new[s[1] if s else "delegate"] += 1
            if s:
                guard(s[0])
            if "disc_risk" in plan:
                p = plan["disc_risk"] | dict(
                    t=t,
                    old=d["code"],
                    action=s[0] if s else None,
                    old_label=d["defense"],
                    decision=s[1] if s else "delegate",
                )
                memory.append(p)
                records.append(p)
    actual = [h for h in feedback if h["damage"]]
    summary = dict(
        group=n,
        id=i,
        impacts=len(feedback),
        loss=sum(q["damage"] for q in feedback),
        damaging=len(actual),
        covered=sum(bool(q["actions"]) for q in actual),
        before=old,
        selected=new,
    )
    print(
        n, i, summary["loss"], summary["covered"], "/", summary["damaging"], dict(new), flush=True
    )
    return dict(raw=v["sha256"], observations=records, health=feedback, summary=summary)


if __name__ == "__main__":
    path = LOG / "defense" / sys.argv[1]
    path.mkdir(exist_ok=False, parents=True)
    seal(
        path / "files.json",
        manifest(
            [
                BASE / "disc_review.py",
                BASE / "disc_path.py",
                BASE / "intervals.py",
                CONF / "arc01.json",
            ]
        ),
    )
    for part in sys.argv[2:]:
        label, id0 = part.split("/")
        data = assess(label, int(id0))
        seal(path / (label + "-" + id0 + ".json"), data)
