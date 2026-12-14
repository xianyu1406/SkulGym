"""Isolated paired health-response assay. No fitting to motion or cooldown."""

import argparse
import time
from dataclasses import asdict
from pathlib import Path

from capture import (
    ASSEMBLY,
    HERE,
    ROOT,
    RunConfig,
    Session,
    SkulEnv,
    check_build,
    digest,
    profile_hashes,
    running,
    skulgym,
    step,
    write,
)


def run(folder, offsets, repetitions, air=False):
    cfg = RunConfig(difficulty="normal", start="combat", chapter=1, traits="none", frame_skip=1)
    session = Session(logs=ROOT.parents[1] / "work" / "v2logs")
    if running() or session.bridge.exists():
        raise RuntimeError("Existing session, leaving untouched")
    before = profile_hashes()
    rows = []
    out = dict(
        build=check_build(session),
        schema="skulgym.contact/1",
        config=asdict(cfg),
        seed=12345,
        assembly=ASSEMBLY,
        bridge=digest(HERE / "bin" / "SkulGym.dll"),
        package=skulgym.__file__,
        save_files=len(before),
        trials=rows,
        air=air,
        start=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    )
    folder.mkdir(parents=True, exist_ok=False)
    env = SkulEnv(cfg, session=session)
    try:
        session.start()
        out.update(version=session.status["version"], isolated=session.status["isolated"])
        if out["version"] != "v1.09.02.3a3" or not out["isolated"]:
            raise RuntimeError("version or isolation mismatch")
        for rep in range(1, repetitions + 1):
            for offset in offsets:
                for dash in (False, True):
                    trial = dict(rep=rep, offset=offset, dash=dash, status="pending")
                    rows.append(trial)
                    env.reset(seed=12345)
                    env._contact_test = False
                    stable = 0
                    for _ in range(140):
                        s = step(env, 0)
                        stable = (
                            stable + 1
                            if s["grounded"]
                            and not s["blocked"]
                            and not s["taken"]
                            and s["enemyCount"]
                            and s["dt"] > 0.016
                            else 0
                        )
                        if stable == 10:
                            break
                    if stable < 10 or s["skull"] != "Skul":
                        trial.update(
                            status="interference",
                            map=s["map"],
                            foes=s["enemyCount"],
                            taken=s["taken"],
                        )
                        raise RuntimeError(str(trial))
                    if air:
                        for j in range(12):
                            s = step(env, 3 if j == 0 else 0)
                    trial.update(origin=[s["x"], s["y"]], map=s["map"], frame=s["frame"])
                    for j in range(1, offset + 1):
                        env._contact_test = j == offset
                        s = step(env, 6 if dash and j == 1 else 0)
                    env._contact_test = False
                    for k in (
                        "held",
                        "pressed",
                        "x",
                        "y",
                        "hpBeforeContact",
                        "hpAfterContact",
                        "evasion",
                        "invulnerability",
                        "actionType",
                        "contactSource",
                        "grounded",
                        "wallLeft",
                        "wallRight",
                        "dt",
                        "blocked",
                        "taken",
                        "enemyCount",
                    ):
                        trial[k] = s[k]
                    trial["status"] = (
                        "ok"
                        if s["contactSource"]
                        and not s["taken"]
                        and not s["blocked"]
                        and not s["wallRight"]
                        and not s["wallLeft"]
                        else "invalid"
                    )
                    trial["damage"] = s["hpBeforeContact"] - s["hpAfterContact"]
                    print(
                        rep,
                        offset,
                        dash,
                        trial["status"],
                        s["actionType"],
                        s["contactSource"],
                        s["evasion"],
                        trial["damage"],
                        flush=True,
                    )
                    write(folder / "contact.json", out)
    except Exception as exc:
        out["failure"] = str(exc)
        raise
    finally:
        try:
            session.close()
        finally:
            out.update(
                matched=before == profile_hashes(),
                save_unchanged=session.save_unchanged,
                bridge_removed=not session.bridge.exists(),
                game_exited=not running(),
                stop=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            )
            write(folder / "contact.json", out)
            print("exit", out["matched"], out["bridge_removed"], out["game_exited"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--offsets", nargs="+", type=int, default=[1, 5, 18, 25])
    p.add_argument("--rep", type=int, default=1)
    p.add_argument("--air", action="store_true")
    args = p.parse_args()
    assert args.rep > 0 and min(args.offsets) > 0
    run(args.folder, args.offsets, args.rep, args.air)
