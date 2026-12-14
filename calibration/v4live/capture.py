"""Single isolated instance, immutable records, one sample per input gate."""

import argparse
import gzip
import json
import math
import re
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

import skulgym
from skulgym import RunConfig, SkulEnv
from skulgym.client import ASSEMBLY, Session, digest, profile_hashes, running
from skulgym.spaces import button_mask

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
assert Path.cwd().resolve() == HERE
assert Path(skulgym.__file__).resolve().parent == HERE / "skulgym"
sys.path.append(str(HERE.parent))
from controls import SCHEMA, buttons16, mask  # noqa: E402


def write(path, x):
    path.write_text(json.dumps(x, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8")


def step(env, a):
    action = np.array(buttons16(a), dtype=np.int64)
    assert button_mask(action) == mask(a)
    _, _, t, u, info = env.step(action)
    if t or u:
        raise RuntimeError("unexpected end of episode")
    return info["state"]


def check_build(session):
    manifest = session.game.parents[1] / "appmanifest_1147560.acf"
    match = re.search(r'"buildid"\s+"(\d+)"', manifest.read_text(encoding="utf8"))
    if not match or match[1] != "20492693":
        raise RuntimeError("Unverified Steam build")
    return match[1]


def run(spec, out, seed):
    out.mkdir(exist_ok=False, parents=True)
    cfg = RunConfig(difficulty="normal", start="entry", chapter=1, traits="none", frame_skip=1)
    session = Session(logs=ROOT.parents[1] / "work" / "v2logs")
    if running() or session.bridge.exists():
        raise RuntimeError("Game or preexisting session plugin present, leaving untouched")
    before = profile_hashes()
    meta = dict(
        schema=SCHEMA,
        config=asdict(cfg),
        seed=seed,
        assembly=ASSEMBLY,
        bridge=digest(HERE / "bin" / "SkulGym.dll"),
        package=skulgym.__file__,
        interpreter=sys.executable,
        build=check_build(session),
        isolated=False,
        save_files=len(before),
        sampler="next InControl.UpdateInternal prefix before applying the next request",
        trials=[],
        start=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    )
    write(out / "session.json", meta)
    env = SkulEnv(cfg, session=session)
    try:
        session.start()
        meta.update(version=session.status["version"], isolated=session.status["isolated"])
        if meta["version"] != "v1.09.02.3a3" or not meta["isolated"]:
            raise RuntimeError("unexpected version or missing private save")
        for ix, case in enumerate(spec):
            name = case["name"]
            path = out / f"{ix:03d}-{name}.jsonl.gz"
            record = dict(case=case, file=path.name, seed=seed, status="running")
            meta["trials"].append(record)
            try:
                with gzip.open(path, "xt", encoding="utf8", compresslevel=2) as f:

                    def emit(**row):
                        state = row["state"]
                        invalid = [
                            k
                            for k, v in state.items()
                            if isinstance(v, float) and not math.isfinite(v)
                        ]
                        row["nonfinite"] = {k: str(state[k]) for k in invalid}
                        for k in invalid:
                            state[k] = None
                        f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")

                    _, info = env.reset(seed=seed)
                    s = info["state"]
                    emit(kind="reset", schema=SCHEMA, case=case, seed=seed, state=s)
                    stable = 0
                    for _ in range(240):
                        s = step(env, 0)
                        emit(kind="settle", action=0, state=s)
                        stable = (
                            stable + 1
                            if (
                                s["grounded"]
                                and not s["blocked"]
                                and not s["dialogue"]
                                and s["dt"] > 0.016
                                and not s["held"]
                                and abs(s["vx"]) < 1e-5
                            )
                            else 0
                        )
                        if stable >= 15:
                            break
                    if (
                        stable < 15
                        or s["enemyCount"]
                        or s["difficulty"] != -1
                        or any(s["traits"])
                        or s["skull"] != "Skul"
                        or s["chapter"] != "Chapter1"
                    ):
                        raise RuntimeError(
                            "invalid initial state "
                            + str(
                                [
                                    s[x]
                                    for x in (
                                        "map",
                                        "skull",
                                        "enemyCount",
                                        "grounded",
                                        "vx",
                                        "dt",
                                        "held",
                                    )
                                ]
                            )
                        )
                    print(ix, name, s["map"], s["skull"], s["x"], s["y"], s["bounds"], flush=True)
                    record.update(start_frame=s["frame"], map=s["map"], skull=s["skull"])
                    for j, a in enumerate(case["keys"], 1):
                        s = step(env, a)
                        emit(
                            kind="frame",
                            i=j,
                            action=a,
                            requested=mask(a),
                            buttons=buttons16(a),
                            state=s,
                        )
                record["status"] = "complete"
            except Exception as exc:
                record.update(status="failed", error=str(exc))
                raise
            finally:
                if path.exists():
                    record["sha256"] = digest(path)
                write(out / "session.json", meta)
    finally:
        try:
            session.close()
        finally:
            meta.update(
                stop=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                save_unchanged=session.save_unchanged,
                matched=before == profile_hashes(),
                bridge_removed=not session.bridge.exists(),
                game_exited=not running(),
            )
            write(out / "session.json", meta)
            print(
                "Exit checks:",
                meta["matched"],
                meta["bridge_removed"],
                meta["game_exited"],
                flush=True,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("spec", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seed", type=int, default=12345)
    args = p.parse_args()
    run(json.loads(args.spec.read_text(encoding="utf8")), args.out, args.seed)
