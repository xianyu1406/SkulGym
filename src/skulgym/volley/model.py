"""Numerical entities only. One world per thread. Positions and velocities are 1e-5 world units."""

import warp as wp
from .. import layout as L

wp.set_module_options({"enable_backward": False})


@wp.kernel
def pulse(
    s: wp.array2d(dtype=int),
    control: wp.array2d(dtype=int),
    keep: wp.array3d(dtype=int),
    shots: wp.array3d(dtype=int),
    events: wp.array2d(dtype=int),
    frame: wp.array3d(dtype=int),
    old: wp.array2d(dtype=int),
    capacity: int,
):
    i = wp.tid()
    for k in range(10 + capacity * 3):
        events[i, k] = 0
    if frame[i, 0, 0] == 1:
        x = (s[i, L.X] - 67) * 100
        y = s[i, L.Y] * 100
        # A one-tick pulse transports all actors. New salvos move once on spawn.
        for a in range(2):
            if keep[i, a, 0] > 0:
                count = keep[i, a, 3]
                if count < 0:
                    count += 1
                elif count == 0:
                    if wp.abs(keep[i, a, 1] - x) <= control[i, 0]:
                        count = 1
                        events[i, 7 + a] = 1
                else:
                    count += 1
                if count == control[i, 1] + 1:
                    events[i, a] = 1
                    for j in range(6):
                        found = int(-1)
                        for b in range(capacity):
                            if found < 0 and shots[i, b, 0] == 0:
                                found = b
                        if found < 0:
                            events[i, 2] += 1
                            control[i, 5] += 1
                        else:
                            control[i, 4] += 1
                            shots[i, found, 0] = control[i, 4]
                            shots[i, found, 1] = keep[i, a, 0]
                            shots[i, found, 2] = keep[i, a, 1]
                            shots[i, found, 3] = keep[i, a, 2] + 80000
                            shots[i, found, 4] = (
                                12990 if j == 0 or j == 5 else (-12990 if j == 2 or j == 3 else 0)
                            )
                            shots[i, found, 5] = (
                                15000
                                if j == 1
                                else (-15000 if j == 4 else (7500 if j < 3 else -7500))
                            )
                            shots[i, found, 6] = 0
                            shots[i, found, 7] = 1
                if count >= control[i, 1] + 1:
                    count = -control[i, 2]
                keep[i, a, 3] = count
        for b in range(capacity):
            if shots[i, b, 0] != 0:
                shots[i, b, 2] += shots[i, b, 4]
                shots[i, b, 3] += shots[i, b, 5]
                shots[i, b, 6] += 1
                dx = wp.abs(shots[i, b, 2] - (old[i, 0] - 67) * 100) - 26757
                dy = shots[i, b, 3] - old[i, 1] * 100
                d = control[i, 3]
                contact = dx <= d and dy >= -d and dy <= 85392 + d
                if contact:
                    safe = frame[i, 0, 8] != 0
                    harm = 0 if safe else wp.min(s[i, L.HP], control[i, 7])
                    s[i, L.HP] -= harm
                    frame[i, 0, 4] = s[i, L.HP]
                    events[i, 3] += 1
                    events[i, 4] += int(safe)
                    events[i, 5] += harm
                    events[i, 10 + 3 * b] = shots[i, b, 0]
                    events[i, 11 + 3 * b] = shots[i, b, 1]
                    events[i, 12 + 3 * b] = harm
                if contact or shots[i, b, 6] >= control[i, 6]:
                    shots[i, b, 0] = 0
                    events[i, 6] += 1
                else:
                    events[i, 9] += 1
