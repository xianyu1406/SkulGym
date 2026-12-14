"""Offline room initialization. No trial numbers or future enemy states reach a policy."""

from common53 import *
from scene52 import scene
import torch
from skulgym.volley.core import Volley, setup
from skulgym.volley.policy import features, Guard, correct
from skulgym.mob.network import baseline, SetActor, decide
from skulgym import layout as L


def room(t, version="calibrated", firing=True, variant=None, stream=None):
    seed = t["seed"]
    stream = stream or 5200 + t["rep"]
    c = scene(t, stream) | dict(ranged=firing and seed == 17)
    if version == "old":
        return c
    cfg = read(CFG / "physics.json")
    family = variant if variant is not None else stream % 2
    positions, speeds, wait, drift, start = cfg["profiles"][str(seed)][family]
    actors = []
    for i, (x, v, d, g, begin) in enumerate(
        zip(positions, speeds, wait, drift, start, strict=True)
    ):
        # Early patrol has a finite travel range. The two leftward patrols in
        # room 24 stop before their faster alerted pursuit begins.
        stop = d
        if seed == 694 and i == 1:
            stop = 40
        if seed == 694 and i == 4 and family:
            stop = 94
        direction = 1 if x < 0 or (seed == 694 and i == 0) or g > 0 else -1
        alert = 7400 if seed == 694 and i >= 2 else 0
        # Recovery at visible impact plus a 1-2 tick reacquisition lag.
        plan = [
            v,
            begin,
            stop,
            g,
            alert,
            1 + (i + family) % 2,
            0,
            1 + (stream * 73 + i * 29 + family * 13) % 97,
        ]
        actors.append(
            dict(
                id=i + 1,
                x=x,
                speed=round(v / 100),
                face=direction,
                awake=1,
                delay=d,
                goal=int(i < 3),
                plan=plan,
            )
        )
    return c | dict(actors=actors)


def branch(device, trained=True):
    core = SetActor().to(device)
    core.load_state_dict(
        torch.load(V52 / "model/selected.pt", map_location=device, weights_only=True)
    )
    out = Guard().to(device)
    if trained:
        out.load_state_dict(
            torch.load(OUT / "model/guard.pt", map_location=device, weights_only=True)
        )
    return baseline(device), core.requires_grad_(False), out


def decision(e, lo, core, arm):
    mode = "urgent" if arm in ("urgent", "rule") else "near" if arm == "near" else "all"
    a, slot, other, x = decide(e, lo, mode, core)
    p, z = features(e, x, a)
    return a, p, z, x, slot, other
