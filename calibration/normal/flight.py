"""Online, causal feedback primitives. Landing skill predicts local reach only."""

import numpy as np
from itertools import product
from pathlib import Path

# Each tuple sets thresholds on measured vertical velocity, number of allowed
# bursts and earliest age of a second burst within the same action window.
CHOICES = [(v, -99.0, 0, 0) for v in (-99.0, 3.0, -2.0, -6.0)] + [
    (v, w, n, d)
    for v, w, (n, d) in product(
        (-99.0, 3.0, -2.0, -6.0), (3.0, -4.0, -10.0), ((1, 0), (2, 16), (2, 20))
    )
]


def features(distance, height, width, room, charges, solid, foe, lead):
    return [
        distance / 10,
        height / 5,
        min(5, width) / 5,
        min(6, room) / 6,
        charges / 2,
        float(solid),
        foe / 6,
        lead / 120,
    ]


def forward(features, net):
    z = np.array(features, dtype=np.float32)
    for i in (0, 2, 4):
        z = net[f"{i}.weight"] @ z + net[f"{i}.bias"]
        if i != 4:
            z = np.tanh(z)
    return z


def control(vy, dy, dx, ready, air_spent, age, bursts, choice, headroom, moving=True):
    v, w, n, d = CHOICES[choice]
    if not air_spent and vy <= v and headroom > 0.15 and age >= 24:
        return "double"
    if (
        ready
        and bursts < n
        and vy <= w
        and dy < -0.07
        and dx > 1.84
        and moving
        and (air_spent or v < -80)
    ):
        if not bursts and age >= 24 or bursts == 1 and d <= age < 24:
            return "boost"
    return "guide"
