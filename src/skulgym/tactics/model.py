"""Fixed step ground combat. All hit tests precede resolution. Actor rows are in canonical spawn order."""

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
    cap: int,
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
            w[i, 1] = held if held == s[i, L.LOCK_DIR] else 0
        s[i, L.ROOT_MOVE] = 0
        j_age = s[i, L.AGE] - 1
        if j_age >= 1 and j_age <= 5:
            stride = (7000 * j_age + 30) // 60 - (7000 * (j_age - 1) + 30) // 60
            s[i, L.X] += stride * w[i, 1]

    # Reconstruct charge history only from actual activation edges.
    if s[i, L.E_BEGIN] == 7:
        w[i, 2] = 2 if w[i, 0] > 0 else 1
        w[i, 0] = 0 if w[i, 2] == 2 else 24
    elif w[i, 0] > 0:
        w[i, 0] -= 1
    if w[i, 0] == 0 and s[i, L.DCD] == 0:
        w[i, 2] = 0

    s[i, L.X] = wp.clamp(s[i, L.X], w[i, 3], w[i, 4])

    cast = s[i, L.E_CAST]
    face = s[i, L.LOCK_DIR]
    # Mark local alerts and strikes without reading partially advanced actors.
    for j in range(cap):
        o = 8 + 28 * j
        dx = w[i, o + 8] - s[i, L.X]
        living = w[i, o + 10] != 0 and w[i, o + 9] > 0
        hit = bool(False)
        if living and cast > 0:
            b = L.A_TICKS + 7 * (cast - 1)
            hit = (
                dx * face <= c[b + 5] + w[i, o + 17]
                and dx * face >= -c[b + 2] - w[i, o + 17]
                and s[i, L.Y] <= c[L.BOSS_H] + c[b + 3]
            )
        w[i, o + 14] = int(living and (wp.abs(dx) <= p[2] or hit))
        w[i, o + 15] = int(hit)
    for j in range(cap):
        o = 8 + 28 * j
        if w[i, o + 10] != 0 and w[i, o + 9] > 0 and w[i, o] == 0:
            direct = w[i, o + 14] != 0
            alert = bool(False)
            for a in range(cap):
                b0 = 8 + 28 * a
                if w[i, b0 + 14] != 0 and wp.abs(w[i, b0 + 8] - w[i, o + 8]) <= p[3]:
                    alert = True
            if direct or alert:
                w[i, o] = 1
                w[i, o + 1] = p[4] if direct else 1

    for j in range(cap):
        o = 8 + 28 * j
        ix = o + 8
        hp = o + 9
        old_x = w[i, ix]
        start = w[i, o + 2]
        newhit = int(0)
        attempt = int(0)
        evaded = int(0)
        dealt = int(0)
        got = int(0)
        interrupted = int(0)
        ranged = w[i, o + 16] == 3
        wind = w[i, o + 19]
        if w[i, hp] > 0 and w[i, o + 10] != 0:
            # Hit recovery may coincide with another strike. The actor
            # turns to reacquire the player before that new interruption.
            if w[i, o + 3] == 1:
                w[i, o + 4] = 1 if x0 >= w[i, ix] else -1
            if start == wind:
                direction = w[i, o + 4]
                newhit = 1
                dist = (x0 + p[12] - w[i, ix]) * direction
                if ranged:
                    w[i, o + 23] = w[i, ix] + direction * 1050
                    w[i, o + 24] = direction * 283
                    w[i, o + 25] = 55
                elif (
                    dist >= -c[L.ENEMY_BACK] - c[L.PLAYER_HALF] - 20
                    and dist <= c[L.ENEMY_REACH] + c[L.PLAYER_HALF] + 20
                    and y0 <= c[L.ENEMY_HEIGHT] + 20
                ):
                    attempt = 1
                    if safe:
                        evaded = 1
                    else:
                        got = wp.min(w[i, o + 21], s[i, L.HP])
                        s[i, L.HP] -= got
                        s[i, L.PUSH_T] = 1
                        s[i, L.PUSH_D] = direction
            if w[i, o + 15] != 0:
                # Event position is sampled before the response push.
                interrupted = int(start > 0 and start < wind)
                w[i, o] = 1
                w[i, o + 1] = 0
                w[i, o + 2] = 0
                w[i, o + 3] = p[5]
                w[i, o + 5] = face * (p[11] if cast == 2 else p[10])
                base = c[L.B_DAMAGE] if cast == 2 else c[L.A_DAMAGE]
                r = (s[i, L.RNG] % 100000) * 16807 % 1073741823
                s[i, L.RNG] = r + 1
                dmg = base + (r % 3 - 1) * p[15]
                dealt = wp.min(w[i, hp], dmg)
                w[i, hp] -= dealt
            elif w[i, o] > 0:
                if w[i, o + 3] > 0:
                    age = p[5] - w[i, o + 3] + 1
                    w[i, o + 3] -= 1
                    if w[i, o + 3] == 0 and wp.abs(s[i, L.X] + w[i, 6] - w[i, ix]) <= w[i, o + 18]:
                        w[i, o + 1] = 2
                    if age >= 2 and age <= 10:
                        v = w[i, o + 5]
                        q = p[16 + age - 2]
                        w[i, ix] += (wp.abs(v) * q + 500) // 1000 * (1 if v > 0 else -1)
                if w[i, o + 3] == 0:
                    if w[i, o + 1] > 0:
                        w[i, o + 1] -= 1
                    elif w[i, o + 2] > 0:
                        w[i, o + 2] += 1
                        age = w[i, o + 2]
                        direction = w[i, o + 4]
                        if not ranged and age >= wind - 4 and age <= wind:
                            w[i, ix] += w[i, o + 22] * direction
                        if age > w[i, o + 20]:
                            w[i, o + 2] = 0
                    else:
                        dx = s[i, L.X] - w[i, ix]
                        direction = 1 if dx >= 0 else -1
                        w[i, o + 4] = direction
                        if wp.abs(dx + w[i, 6]) <= w[i, o + 18]:
                            w[i, o + 2] = 1
                            w[i, o + 6] += 1
                        else:
                            w[i, ix] += direction * w[i, o + 7]
            w[i, ix] = wp.clamp(w[i, ix], w[i, 3], w[i, 4])
        # Projectiles survive the owner. The next shot cannot overlap by construction.
        if w[i, o + 25] > 0:
            w[i, o + 23] += w[i, o + 24]
            w[i, o + 25] -= 1
            if wp.abs(x0 - 67 - w[i, o + 23]) <= 490 and y0 < 960:
                attempt = 1
                evaded = int(safe)
                got = 0 if safe else wp.min(s[i, L.HP], w[i, o + 21])
                s[i, L.HP] -= got
                w[i, o + 25] = 0
        w[i, o + 13] = w[i, ix] - old_x
        u = 17 + 12 * j
        log[i, k, u] = w[i, ix]
        log[i, k, u + 1] = w[i, hp]
        log[i, k, u + 2] = w[i, o + 2]
        log[i, k, u + 3] = w[i, o + 4]
        log[i, k, u + 4] = dealt
        log[i, k, u + 5] = newhit
        log[i, k, u + 6] = attempt
        log[i, k, u + 7] = evaded
        log[i, k, u + 8] = got
        log[i, k, u + 9] = interrupted
        log[i, k, u + 10] = w[i, o + 6]
        log[i, k, u + 11] = int(dealt > 0 and w[i, hp] == 0)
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
    cap: int,
):
    i = wp.tid()
    code = int(cmd[i])
    slot = slots[i]
    for k in range(repeat):
        for q in range(17 + 12 * cap):
            trace[i, k, q] = 0
        if k < budget[i] and slot >= 0 and s[i, L.HP] > 0:
            key = code if k == 0 else (0 if code >= 6 and code <= 8 else code % 3)
            one(s, w, c, p, i, k, key, cap, trace)
            if trace[i, k, 6] == 7 and (key == 7 or key == 8):
                s[i, L.INTENT] = 1 if key == 8 else -1
            trace[i, k, 11] = slot
            alive = int(0)
            near = int(-1)
            best = int(1000000)
            for j in range(cap):
                o = 8 + 28 * j
                if w[i, o + 11] > 0 and w[i, o + 9] > 0:
                    alive += 1
                    delta = wp.abs(w[i, o + 8] - s[i, L.X]) + 100000 * (1 - w[i, o + 12])
                    if delta < best:
                        best = delta
                        near = j
            if w[i, 8 + slot * 28 + 9] <= 0:
                slot = near
            trace[i, k, 12] = slot
            trace[i, k, 13] = alive
            trace[i, k, 14] = s[i, L.DCD]
            trace[i, k, 15] = w[i, 0]
            trace[i, k, 16] = w[i, 2]
    slots[i] = slot
