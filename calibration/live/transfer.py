"""One bounded-history observation, one online actor call per decision.
There is no policy optimizer and no simulator import in this process.
"""

import argparse
import datetime
import gzip
import json
import sys
from pathlib import Path

import numpy as np


from capture import (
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
)
from combat import clean
from skulgym.spaces import button_mask

sys.path.extend([str(ROOT / "calibration/v35"), str(ROOT / "src/skulgym/first_hit")])
from keys import buttons, wire  # noqa: E402
from interface import ACTIONS, FEATURES, OUTCOMES, Binding, LiveWindow, controller, expand, judge
from seal import CFG, DATA, WEIGHTS, read, sha, verify, write


def now():
    return datetime.datetime.now().astimezone().isoformat()


def advance(env, code, previous):
    act = np.asarray(buttons(code), np.int64)
    assert wire(code) == button_mask(act)
    _, _, t, u, info = env.step(act)
    s = info["state"]
    if t or u or s["room"] != previous["room"]:
        raise RuntimeError("unexpected outer episode boundary")
    if (
        s["frame"] != previous["frame"] + 1
        or s["unityFrame"] != previous["unityFrame"] + 1
        or s["held"] != wire(code)
    ):
        raise RuntimeError("input or sample mismatch")
    return s


def episode(env, item, case, params, weights, fp, meta):
    def log(kind, **data):
        fp.write(
            json.dumps(clean(dict(kind=kind, **data)), separators=(",", ":"), allow_nan=False)
            + "\n"
        )

    log("plan", trial=item, preparation=case)
    _, info = env.reset(seed=13791)
    s = info["state"]
    stable = 0
    for _ in range(240):
        # Ignore loading gates before the stable playable state.
        *_, info = env.step(np.zeros(16, dtype=np.int64))
        s = info["state"]
        stable = (
            stable + 1
            if s["grounded"]
            and not s["blocked"]
            and not s["dialogue"]
            and not s["held"]
            and abs(s["vx"]) < 1e-5
            and s["dt"] > 0.016
            else 0
        )
        if stable >= 15:
            break
    if (
        stable < 15
        or s["map"] != "05(Clone)"
        or s["chapter"] != "Chapter1"
        or s["items"]
        or s["skull"] != "Skul"
        or any(s["traits"])
        or s["difficulty"] != -1
        or s["taken"]
        or s["damage"]
    ):
        raise RuntimeError("setup mismatch")
    log("spawn", state=s)
    ids = Binding.bind(s, "ent").ids
    for j, code in enumerate(case["keys"], 1):
        s = advance(env, code, s)
        log("prepare", frame=j, code=code, state=s)
    if (
        s["taken"]
        or s["damage"]
        or not s["grounded"]
        or s["blocked"]
        or s["held"]
        or abs(s["vx"]) > 1e-5
    ):
        raise RuntimeError("preparation contaminated")
    window = LiveWindow(s)
    b = window.binding
    target = b.get(s)
    if target is None or b.ids[0] not in ids:
        raise RuntimeError("missing or unexpected start actor")
    meta.update(
        target=b.ids[0],
        slot=ids.index(b.ids[0]),
        dx=target[1],
        dy=target[2],
        facing=s["facing"],
        hp=s["hp"],
        map=s["map"],
        player=s["playerId"],
        start_frame=s["frame"],
    )
    log("start", initial_ids=ids, meta=meta.copy())
    rng = np.random.default_rng(item["rng_seed"])
    age = 0
    for decision in range(24):
        obs = window.obs()
        code, scores = controller(item["policy"], obs, decision, rng, params, weights)
        log("decision", age=age, decision=decision, obs=obs.tolist(), code=code, scores=scores)
        outcome = 0
        for key in expand(code):
            prev = s
            s = advance(env, key, s)
            age += 1
            outcome, events = judge(prev, s, b)
            if not outcome and age == 96:
                outcome = 5
            window.advance(s)
            log(
                "tick",
                frame=age,
                code=key,
                requested=wire(key),
                decision=decision,
                state=s,
                event=events,
                status=outcome,
            )
            if outcome:
                break
        window.finish(code)
        if outcome:
            meta.update(age=age, status=OUTCOMES[outcome], decisions=decision + 1)
            log("terminal", status=meta["status"], obs=window.obs().tolist())
            return
    raise RuntimeError("horizon error")


def run(out):
    sealed = verify()
    protocol = read(CFG / "protocol.json")
    suite = read(DATA / "evaluation.json")
    assert tuple(suite["actions"]) == ACTIONS and tuple(suite["features"]) == FEATURES
    assert (
        "torch" not in sys.modules and Path(skulgym.__file__).resolve().parent == HERE / "skulgym"
    )
    sess = Session(logs=ROOT.parents[1] / "work" / "v35logs")
    if running() or sess.bridge.exists():
        raise RuntimeError("existing game or plugin left untouched")
    if digest(HERE / "bin/SkulGym.dll") != sealed["reference_plugin"]:
        raise RuntimeError("unexpected plugin")
    cfg = RunConfig(frame_skip=1, chapter=1, start="combat", difficulty="normal", traits="none")
    before = profile_hashes()
    with np.load(WEIGHTS, allow_pickle=False) as w:
        weights = {k: w[k] for k in w.files}
    for v in weights.values():
        v.flags.writeable = False
    out.mkdir(exist_ok=False, parents=True)
    meta = dict(
        schema="skul.first-hit/1",
        started=now(),
        module=skulgym.__file__,
        python=sys.executable,
        actor=sha(WEIGHTS),
        freeze=sha(DATA / "freeze.json"),
        build=check_build(sess),
        files=len(before),
        trials=[],
    )

    def save():
        write(out / "session.json", meta)

    save()
    try:
        sess.start()
        meta.update(version=sess.status["version"], isolated=sess.status["isolated"])
        if meta["version"] != "v1.09.02.3a3" or not meta["isolated"]:
            raise RuntimeError("unexpected game version")
        env = SkulEnv(cfg, session=sess)
        for item in suite["runs"]:
            if sha(WEIGHTS) != meta["actor"]:
                raise RuntimeError("weights changed")
            case = protocol["holdout"][item["case"]]
            path = out / f"{item['id']:03d}-{item['policy']}-{item['name']}.jsonl.gz"
            trial = item | dict(file=path.name, status="technical")
            meta["trials"].append(trial)
            try:
                with gzip.open(path, "xt", compresslevel=2, encoding="utf8") as fp:
                    episode(env, item, case, suite["params"], weights, fp, trial)
            except KeyboardInterrupt:
                trial["status"] = "abort"
                raise
            except Exception as exc:
                trial["error"] = str(exc)
                if not sess.process or sess.process.poll() is not None or isinstance(exc, OSError):
                    raise
            finally:
                if path.exists():
                    trial["sha256"] = digest(path)
                save()
            print(
                item["id"],
                item["policy"],
                item["name"],
                trial["status"],
                trial.get("age"),
                trial.get("error", ""),
                flush=True,
            )
            if len(meta["trials"]) >= 3 and all(
                x["status"] == "technical" for x in meta["trials"][-3:]
            ):
                raise RuntimeError("persistent instrumentation failure")
    finally:
        try:
            sess.close()
        finally:
            meta.update(
                finished=now(),
                save_unchanged=sess.save_unchanged,
                matched=before == profile_hashes(),
                removed=not sess.bridge.exists(),
                game_exited=not running(),
                actor_after=sha(WEIGHTS),
            )
            save()
            print("exit", meta["matched"], meta["removed"], meta["game_exited"], flush=True)
            verify()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
