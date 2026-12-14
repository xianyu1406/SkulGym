"""Attach a route-value proposal to frozen control as a diagnostic or a candidate.
Not used by the original classifier or by the chapter verifier.
"""

from basech import *
from novelty import Recurrence


class CycleMode:
    def reset_area(self):
        super().reset_area()
        self.detector = Recurrence()
        self.advisor = "monitor"
        self.offer = None
        self.live_control = False
        self.suggestion = None

    def tick(self, b, s, t):
        ev = super().tick(b, s, t)
        self.detector.observe(s, t, self.g, ev)
        return ev

    def route_to(self, s, t, o, known):
        old = super().route_to(s, t, o, known)
        new = self.detector.advise(self.g, s, t, o, old)
        if new:
            self.suggestion = new[0].row()
            self.offer = self.detector.assessment
            if self.advisor == "enabled":
                self.corridor.fallback_tick = t
                if new[0].mode == "walk" and not new[0].src.inside(new[0].target):
                    self.motion.scout = (
                        1 if new[0].target > s["footX"] else -1,
                        s["footY"],
                        t + 92,
                    )
                return new
        return old

    def mission(self, s, t):
        self.offer = None
        self.suggestion = None
        d = super().mission(s, t)
        if self.offer:
            d["loop_warning"] = self.offer
            d["option"] = self.suggestion
            d["option_mode"] = self.advisor
        return d


def score(name, ids, tag):
    from inspectch import sample
    from brain import Chosen, make_runner

    class Advisor(CycleMode, Chosen):
        pass

    out = LOG / "diagnosis" / name / tag
    out.mkdir(exist_ok=False, parents=True)
    rows = []
    for i in ids:
        traj = runs(name)[i]
        records = []
        proposals = []
        stats = Counter()
        for t, s, d, e in sample(name, i, None):
            if t == 0:
                runner = make_runner(traj["arm"], s, 1, 3800)
                runner.c = Advisor(traj["arm"], runner.c.nets)
                runner.c.observe(s, 0)
            plan, key = runner.select()
            assert key == e["key"], (t, key, e["key"])
            if plan and plan.get("loop_warning"):
                opt = plan["option"]
                msg = plan["loop_warning"]
                proposals.append(
                    dict(
                        t=t,
                        id=i,
                        phase=name,
                        map=s["map"],
                        status=traj["status"],
                        arm=traj["arm"],
                        age=msg["window"],
                        cycle=msg["cycle"],
                        x=s["footX"],
                        y=s["footY"],
                        task=plan["task"],
                        original=plan["nav"],
                        alternative=opt["mode"],
                        aim=opt["at"],
                        height=opt["landing"][2],
                        assessment=typed(msg["choices"]),
                    )
                )
            event, stop = runner.tick(key, e["state"])
            records.append((e["loss"], e["dealt"], s["footX"], s["footY"], s["grounded"]))
        for r in proposals:
            future = records[r["t"] : r["t"] + 90]
            r.update(
                observed=len(future),
                old_loss=sum(a[0] for a in future),
                old_output=sum(a[1] for a in future),
                net_dx=round(future[-1][2] - r["x"], 3),
                net_dy=round(future[-1][3] - r["y"], 3),
            )
            rows.append(r)
        print(
            i,
            traj["status"],
            len(proposals),
            [(a["t"], a["original"], a["alternative"], a["aim"]) for a in proposals[:2]],
            flush=True,
        )
    if rows:
        csvout(out / "candidates.csv", rows)
    write(
        out / "check.json",
        dict(verified=ids, mode="counterfactual only, no outcome credited", n=len(rows)),
    )


if __name__ == "__main__":
    score(sys.argv[1], list(map(int, sys.argv[3:])), sys.argv[2])
