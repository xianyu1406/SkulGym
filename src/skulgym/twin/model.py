"""Only priority is mutable. Actor identity is the physical slot for the entire episode."""

import warp as wp
from .. import layout as L
from ..duel41.model import one

wp.set_module_options({"enable_backward": False})


@wp.kernel
def advance(
    s: wp.array2d(dtype=int),
    w: wp.array2d(dtype=int),
    c: wp.array(dtype=int),
    p: wp.array(dtype=int),
    cmd: wp.array(dtype=wp.int64),
    slots: wp.array(dtype=int),
    budget: wp.array(dtype=int),
    trace: wp.array3d(dtype=int),
    repeat: int,
):
    i = wp.tid()
    code = int(cmd[i])
    slot = slots[i]
    for k in range(repeat):
        for a in range(39):
            trace[i, k, a] = 0
        if k < budget[i] and s[i, L.HP] > 0 and (s[i, L.BHP] > 0 or s[i, L.HP2] > 0):
            key = code if k == 0 else (0 if code >= 6 and code <= 8 else code % 3)
            one(s, w, c, p, i, k, key, slot, trace)
            trace[i, k, 33] = slot
            trace[i, k, 35] = int(s[i, L.BHP] == 0 and trace[i, k, 15] > 0) + 2 * int(
                s[i, L.HP2] == 0 and trace[i, k, 26] > 0
            )
            if s[i, L.BHP] == 0 and s[i, L.HP2] > 0:
                slot = 1
            elif s[i, L.HP2] == 0 and s[i, L.BHP] > 0:
                slot = 0
            trace[i, k, 34] = slot
            trace[i, k, 36] = s[i, L.DCD]
            trace[i, k, 37] = w[i, 9]
            trace[i, k, 38] = w[i, 18]
    slots[i] = slot
