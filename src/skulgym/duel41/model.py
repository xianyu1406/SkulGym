"""Integer V4.1 kernel. One thread per duel, deadline and target checked after every tick."""

import warp as wp

from .. import kernels as K
from .. import battle as B
from .. import layout as L

wp.set_module_options({"enable_backward": False})


@wp.func
def one(
    s: wp.array2d(dtype=int),
    w: wp.array2d(dtype=int),
    c: wp.array(dtype=int),
    p: wp.array(dtype=int),
    i: int,
    k: int,
    code: int,
    slot: int,
    log: wp.array3d(dtype=int),
):
    for j in range(10):
        s[i, L.E_BEGIN + j] = 0
    active = s[i, L.DASH] > 0
    x0 = s[i, L.X]
    y0 = s[i, L.Y]
    command = B.choose(s, i, c, code)
    d = K.begin(s, i, c, command)
    s[i, L.BUTTON] = command // 3
    if active and s[i, L.DASH] == 0:
        s[i, L.SAFE] = 0
    safe = s[i, L.SAFE] > 0
    K.tick(s, i, c, d)
    if s[i, L.MODE] == 2:
        if s[i, L.E_BEGIN] == 2:
            held = int(code % 3 == 2) - int(code % 3 == 1)
            w[i, 8] = held if held == s[i, L.LOCK_DIR] else 0
        s[i, L.ROOT_MOVE] = 0
        j_age = s[i, L.AGE] - 1
        if j_age >= 1 and j_age <= 5:
            stride = (7000 * j_age + 30) // 60 - (7000 * (j_age - 1) + 30) // 60
            s[i, L.X] += stride * w[i, 8]

    # Reconstruct charge history only from actual activation edges.
    if s[i, L.E_BEGIN] == 7:
        w[i, 18] = 2 if w[i, 9] > 0 else 1
        w[i, 9] = 0 if w[i, 18] == 2 else 24
    elif w[i, 9] > 0:
        w[i, 9] -= 1
    if w[i, 9] == 0 and s[i, L.DCD] == 0:
        w[i, 18] = 0

    s[i, L.X] = wp.clamp(s[i, L.X], p[0], p[1])
    # Awake by local proximity or by a connected ground attack, then alert neighbours.
    cast = s[i, L.E_CAST]
    face = s[i, L.LOCK_DIR]
    connect = int(0)
    alarm = int(0)
    for j in range(2):
        o = 10 * j
        ix = L.BX if j == 0 else L.X2
        hp = L.BHP if j == 0 else L.HP2
        dx = s[i, ix] - s[i, L.X]
        if s[i, hp] > 0:
            if cast > 0:
                b = L.A_TICKS + 7 * (cast - 1)
                if (
                    dx * face <= c[b + 5] + c[L.BOSS_HALF]
                    and dx * face >= -c[b + 2] - c[L.BOSS_HALF]
                    and s[i, L.Y] <= c[L.BOSS_H] + c[b + 3]
                ):
                    connect = connect | (1 << j)
            if wp.abs(dx) <= p[2] or (connect & (1 << j)) != 0:
                alarm = alarm | (1 << j)
    for j in range(2):
        o = 10 * j
        ix = L.BX if j == 0 else L.X2
        hp = L.BHP if j == 0 else L.HP2
        start = w[i, o + 2]
        newhit = int(0)
        attempt = int(0)
        evaded = int(0)
        dealt = int(0)
        got = int(0)
        interrupted = int(0)
        bit = 1 << j
        direct = (alarm & bit) != 0
        if w[i, o] == 0 and (direct or (alarm != 0 and wp.abs(s[i, L.BX] - s[i, L.X2]) <= p[3])):
            w[i, o] = 1
            w[i, o + 1] = p[4] if direct else 1
        if s[i, hp] > 0:
            # Hit recovery may coincide with another strike. The actor
            # turns to reacquire the player before that new interruption.
            if w[i, o + 3] == 1:
                w[i, o + 4] = 1 if x0 >= s[i, ix] else -1
            if start == p[7]:
                direction = w[i, o + 4]
                newhit = 1
                dist = (x0 + p[12] - s[i, ix]) * direction
                if (
                    dist >= -c[L.ENEMY_BACK] - c[L.PLAYER_HALF] - 20
                    and dist <= c[L.ENEMY_REACH] + c[L.PLAYER_HALF] + 20
                    and y0 <= c[L.ENEMY_HEIGHT] + 20
                ):
                    attempt = 1
                    if safe:
                        evaded = 1
                    else:
                        got = wp.min(c[L.SWIPE_DMG], s[i, L.HP])
                        s[i, L.HP] -= got
                        s[i, L.PUSH_T] = 1
                        s[i, L.PUSH_D] = direction
            if (connect & bit) != 0:
                # Event position is sampled before the response push.
                interrupted = int(start > 0 and start < p[7])
                w[i, o] = 1
                w[i, o + 1] = 0
                w[i, o + 2] = 0
                w[i, o + 3] = p[5]
                w[i, o + 5] = face * (p[11] if cast == 2 else p[10])
                base = c[L.B_DAMAGE] if cast == 2 else c[L.A_DAMAGE]
                r = (s[i, L.RNG] % 100000) * 16807 % 1073741823
                s[i, L.RNG] = r + 1
                dmg = base + (r % 3 - 1) * p[15]
                dealt = wp.min(s[i, hp], dmg)
                s[i, hp] -= dealt
            elif w[i, o] > 0:
                if w[i, o + 3] > 0:
                    age = p[5] - w[i, o + 3] + 1
                    w[i, o + 3] -= 1
                    if w[i, o + 3] == 0 and wp.abs(s[i, L.X] - s[i, ix]) <= p[6]:
                        w[i, o + 1] = 2
                    if age >= 2 and age <= 10:
                        v = w[i, o + 5]
                        q = p[16 + age - 2]
                        s[i, ix] += (wp.abs(v) * q + 500) // 1000 * (1 if v > 0 else -1)
                if w[i, o + 3] == 0:
                    if w[i, o + 1] > 0:
                        w[i, o + 1] -= 1
                    elif w[i, o + 2] > 0:
                        w[i, o + 2] += 1
                        age = w[i, o + 2]
                        direction = w[i, o + 4]
                        if age >= p[7] - 4 and age <= p[7]:
                            s[i, ix] += 40 * direction
                        if age > p[8]:
                            w[i, o + 2] = 0
                    else:
                        dx = s[i, L.X] - s[i, ix]
                        direction = 1 if dx >= 0 else -1
                        w[i, o + 4] = direction
                        if wp.abs(dx) <= p[6]:
                            w[i, o + 2] = 1
                            w[i, o + 6] += 1
                        else:
                            s[i, ix] += direction * w[i, o + 7]
        s[i, ix] = wp.clamp(s[i, ix], p[0], p[1])
        u = 11 + 11 * j
        log[i, k, u] = s[i, ix]
        log[i, k, u + 1] = s[i, hp]
        log[i, k, u + 2] = w[i, o + 2]
        log[i, k, u + 3] = w[i, o + 4]
        log[i, k, u + 4] = dealt
        log[i, k, u + 5] = newhit
        log[i, k, u + 6] = attempt
        log[i, k, u + 7] = evaded
        log[i, k, u + 8] = got
        log[i, k, u + 9] = interrupted
        log[i, k, u + 10] = w[i, o + 6]
    log[i, k, 0] = 1
    log[i, k, 1] = code
    log[i, k, 2] = s[i, L.X]
    log[i, k, 3] = s[i, L.Y]
    log[i, k, 4] = s[i, L.HP]
    log[i, k, 5] = s[i, L.FACE]
    log[i, k, 6] = s[i, L.E_BEGIN]
    log[i, k, 7] = s[i, L.E_CAST]
    log[i, k, 8] = int(safe)
    log[i, k, 9] = s[i, L.MODE]
    log[i, k, 10] = s[i, L.SERIAL]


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
    hp = L.BHP if slot == 0 else L.HP2
    for k in range(repeat):
        for a in range(33):
            trace[i, k, a] = 0
        if k < budget[i] and s[i, L.HP] > 0 and s[i, hp] > 0:
            key = code if k == 0 else (0 if code >= 6 and code <= 8 else code % 3)
            one(s, w, c, p, i, k, key, slot, trace)
