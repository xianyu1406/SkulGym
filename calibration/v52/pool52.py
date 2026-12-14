"""Synthetic encounter curriculum. Every start is independent of test room recordings."""

from common52 import *
import random
import torch
from skulgym.mob import prepare, take
from skulgym import layout as L


def design(count, stream, amount, external=False):
    r = random.Random(stream)
    pool = []
    for j in range(amount):
        # A visibly committed, approaching, recovering or distant actor.
        actors = []
        style = j % 6
        start = r.choice((-1, 1))
        cmd = []
        if j % 4 == 1:
            cmd = [r.choice([7, 8])] + [0] * r.randrange(23, 40)
        if j % 4 == 2:
            cmd = [r.choice([7, 8])] + [0] * 15 + [r.choice([7, 8])] + [0] * r.randrange(23, 38)
        for i in range(count + int(external)):
            sign = start if style in (0, 1) or not i else -start if i == 1 else r.choice((-1, 1))
            if style == 0:
                dx = r.randint(2650, 4200) + i * r.randint(500, 1100)
            elif style == 2:
                dx = r.randint(1600, 3700) + i * r.randint(90, 1200)
            else:
                dx = r.randint(280, 3150)
            phase = (
                r.choice((0, 0, 0, 0, 0, 0, 1, 4, 9, 15, 18, 23, 26, 31, 34, 38))
                if dx < 2080
                else 0
            )
            actors.append(
                dict(
                    id=i + 1,
                    x=sign * dx,
                    face=-sign,
                    phase=phase,
                    instance=int(phase > 0),
                    hp=41 if style < 3 or r.random() < 0.52 else r.randint(4, 40),
                    goal=int(i < count),
                    speed=r.randint(47, 59),
                )
            )
        pool.append(dict(actors=actors, rng=r.randrange(1, 99000), keys=cmd, style=style))
    return pool


def get(cases, device, cap=4, filtering=True):
    b = prepare(cases, device, capacity=cap, seed=52)
    if filtering:
        ix = (b[0][:, L.HP] == 100).nonzero().flatten()
        b = take(b, ix)
    return b


def combine(banks):
    return tuple(torch.cat(q, 0) for q in zip(*banks, strict=True))


def build():
    if (CFG / "train.json").exists():
        raise FileExistsError
    used = set()
    for part, count, seed in [("train", 1500, 52712), ("val", 156, 52728), ("test", 256, 523774)]:
        data = {}
        for i in (1, 2, 3, 4):
            cs = design(min(i, 3), seed + i, count if i != 3 else 2 * count, i == 4)
            data[str(i)] = []
            for x in cs:
                mark = (tuple((a["x"], a["phase"], a["hp"]) for a in x["actors"]), tuple(x["keys"]))
                if mark in used:
                    continue
                used.add(mark)
                data[str(i)].append(x)
        write(CFG / (part + ".json"), data)


def banks(part, device):
    return {int(k): get(v, device) for k, v in read(CFG / (part + ".json")).items()}


if __name__ == "__main__":
    build()
