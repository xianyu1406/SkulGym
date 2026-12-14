"""Freeze episode assignments and deployment contract before the first blind decision."""

from common53 import *


def seal():
    assert not (OUT / "exam").exists() and not (OUT / "exam-lock.json").exists()
    for n, h in read(OUT / "protocol.json")["schedules"].items():
        assert sha(OUT / (n + "-order.json")) == h
    for n in ("development", "screen"):
        check(read(OUT / n / "session.json"))
    files = [
        OUT / "protocol.json",
        OUT / "fitted.json",
        OUT / "training/checkpoints.csv",
        OUT / "training/curve.jsonl",
        OUT / "training/examples.npz",
        OUT / "training/training-bank.pt",
        OUT / "training/heldout.csv",
        V52 / "model/selected.npz",
        V52 / "model/selected.pt",
        ROOT / "reports-v5/model/actor.npz",
        ROOT / "reports-v5/model/agent.pt",
        ROOT / "reports-v5.1/model/active.npz",
        ROOT / "reports-v5.1.1/model/defence.npz",
        ROOT / "calibration/v4live/bin/SkulGym.dll",
        ROOT / "calibration/v4live/run_duel.py",
        ROOT / "calibration/v41/online41.py",
        ROOT / "src/skulgym/duel/signals.py",
        ROOT / "volley-native/src/lib.rs",
    ]
    for name in ("audit52", "pilot52", "common52", "score52", "scene52"):
        files.append(ROOT / "calibration/v52" / (name + ".py"))
    for d, glob in [
        (OUT / "model", "*"),
        (OUT, "*-order.json"),
        (CFG, "*.json"),
        (ROOT / "calibration/v53", "*.py"),
        (ROOT / "src/skulgym/volley", "*.py"),
        (ROOT / "src/skulgym/mob", "*.py"),
    ]:
        files += sorted(d.glob(glob))
    manifest = {p.relative_to(ROOT).as_posix(): sha(p) for p in files}
    for phase in ("exam", "timing", "supplement", "follow"):
        order = read(OUT / (phase + "-order.json"))
        assert all(digest(q["keys"]) == q["hash"] for q in order)
        lock = dict(
            physics="Compare V52 delays vs V53 at identical independent closed-loop keys cadence. Main calibrated model selects patrol family once from visible spawn positions. Also report unconditional sampled family and handoff alignment. Two-tick event match fixed.",
            time=now(),
            name=phase,
            n=len(order),
            files=manifest,
            charge="All losses counted. Distinct positive health observations tied to stable source, shot and attack identities. Discharge is not evasion. Three kills are not room clear.",
        )
        write(OUT / (phase + "-lock.json"), lock)
        print(phase, len(order), len(manifest))


if __name__ == "__main__":
    seal()
