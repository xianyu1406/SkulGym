"""Single-owner arenas. One Warp thread advances one entire decision.

All mutable state is int32. The only floating point operations encode observations
and rewards, so hardware rounding cannot feed back into transitions.
"""

import warp as wp

from . import battle as B
from . import layout as L

wp.set_module_options({"enable_backward": False})


@wp.func
def mix(key: int):
    u = wp.uint32(key)
    u = (u ^ (u >> wp.uint32(16))) * wp.uint32(73244475)
    u = (u ^ (u >> wp.uint32(16))) * wp.uint32(73244475)
    return int((u ^ (u >> wp.uint32(16))) & wp.uint32(2147483647))


@wp.func
def draw(s: wp.array2d(dtype=int), i: int, n: int):
    # A private counter, hashed before use. No global stream or atomics.
    x = s[i, L.RNG]
    s[i, L.RNG] = (x + 1) & 1073741823
    return mix(x) % n


@wp.func
def spawn(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), seed: int):
    if seed >= 0:
        s[i, L.KEY] = mix(seed ^ mix(i + 1))
        s[i, L.EP] = 0
        s[i, L.TOTAL] = 0
    else:
        s[i, L.EP] = (s[i, L.EP] + 1) & 1073741823
    s[i, L.RNG] = mix(s[i, L.KEY] ^ mix(s[i, L.EP] + 1)) & 1073741823
    for k in range(L.T, L.STATE):
        s[i, k] = 0
    for k in range(L.HELD, L.T):
        s[i, k] = 0
    a = c[L.SPAWN_JITTER]
    s[i, L.X] = c[L.SPAWN_X] + draw(s, i, 2 * a + 1) - a
    s[i, L.BX] = c[L.BOSS_SPAWN_X] + draw(s, i, 2 * a + 1) - a
    face = 1 if s[i, L.X] <= s[i, L.BX] else -1
    s[i, L.FACE] = face
    s[i, L.INTENT] = face
    s[i, L.DIR] = -face
    s[i, L.GROUND] = 1
    s[i, L.JUMPS] = 2
    s[i, L.HP] = c[L.PLAYER_HP]
    s[i, L.BHP] = c[L.BOSS_HP]
    s[i, L.X2] = c[L.TARGET2_X]
    s[i, L.HP2] = c[L.BOSS_HP] if c[L.COMBAT] > 1 and c[L.TARGETS] == 2 else 0
    s[i, L.W1] = c[L.BOSS_HALF]
    s[i, L.H1] = c[L.BOSS_H]
    s[i, L.W2] = c[L.BOSS_HALF]
    s[i, L.H2] = c[L.BOSS_H]
    s[i, L.TIMER] = c[L.CHASE_TICKS] + draw(s, i, c[L.CHASE_JITTER] + 1)


@wp.func
def legal(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), a: int):
    if a == 0:
        return True
    if a < 0 or a >= L.ACTIONS or s[i, L.MOVE] > 0:
        return False
    if c[L.MOTION_V2] != 0 and a < 9:
        if a < 3:
            return True
        if a < 6:
            return s[i, L.JUMPS] > 0 and s[i, L.BUTTON] != 1
        return s[i, L.DCD] == 0 and s[i, L.BUTTON] != 2
    if s[i, L.DASH] > 0:
        return False
    if a < 3:
        return True
    if a < 6:
        return s[i, L.JUMPS] > 0
    if a < 9:
        return s[i, L.DCD] == 0
    return a < 12 or s[i, L.SCD] == 0


@wp.func
def begin(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), a: int):
    d = int(a % 3 == 2) - int(a % 3 == 1)
    if c[L.MOTION_V2] != 0:
        if a >= 3:
            s[i, L.FACE] = s[i, L.INTENT]
        if d != 0 and a < 6 and s[i, L.DASH] == 0 and s[i, L.TRAIL] == 0:
            s[i, L.INTENT] = d
    if (
        d != 0
        and (c[L.MOTION_V2] == 0 or a < 3 or a >= 9)
        and s[i, L.DASH] == 0
        and s[i, L.TRAIL] == 0
    ):
        s[i, L.FACE] = d
    if a >= 12:
        s[i, L.MOVE] = 2
        s[i, L.LEFT] = c[L.SKILL_WIND] + c[L.SKILL_LIVE] + c[L.SKILL_END]
        s[i, L.SCD] = c[L.SKILL_CD]
    elif a >= 9:
        s[i, L.MOVE] = 1
        s[i, L.LEFT] = c[L.ATK_WIND] + c[L.ATK_LIVE] + c[L.ATK_END]
    elif a >= 6:
        s[i, L.DASH_FACE] = s[i, L.FACE]
        s[i, L.TRAIL] = 0
        s[i, L.DASH] = c[L.DASH_TICKS]
        s[i, L.SAFE] = wp.max(s[i, L.SAFE], c[L.DASH_SAFE])
        s[i, L.DCD] = c[L.DASH_CD]
        if c[L.MOTION_V2] != 0:
            if s[i, L.COMBO] > 0:
                s[i, L.COMBO] = 0
            else:
                s[i, L.COMBO] = c[L.DASH_WINDOW] + 1
                s[i, L.DCD] = 0
    elif a >= 3:
        if c[L.MOTION_V2] != 0:
            s[i, L.VY_REM] = c[L.JUMP_SUB] if s[i, L.GROUND] != 0 else c[L.AIR_JUMP_SUB]
            # Fit sequence jump_out: the motion stops, but x continues along
            # the existing curve. Vertical integration resumes on this tick.
            s[i, L.TRAIL] = wp.max(s[i, L.TRAIL], s[i, L.DASH])
            s[i, L.DASH] = 0
        s[i, L.VY] = c[L.JUMP] if s[i, L.GROUND] != 0 else c[L.AIR_JUMP]
        s[i, L.JUMPS] -= 1
        s[i, L.GROUND] = 0
    return d if a < 6 else 0


@wp.func
def impulse(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), d: int):
    # Extra precision lives in snapshot fields. Public coordinates stay in mm.
    dx = int(0)
    remaining = wp.max(s[i, L.DASH], s[i, L.TRAIL])
    if remaining > 0:
        k = c[L.DASH_TICKS] - remaining
        dx = c[L.DASH_CURVE + k] * s[i, L.DASH_FACE]
        s[i, L.TRAIL] = wp.max(0, s[i, L.TRAIL] - 1)
    elif d != 0:
        s[i, L.INTENT] = d
        if s[i, L.BUTTON] != 1:
            s[i, L.FACE] = d
        dx = d * (1000 * c[L.SPEED] + c[L.SPEED_SUB])
    vy = s[i, L.VY] * 1000 + s[i, L.VY_REM] - 1000 * c[L.GRAVITY] - c[L.GRAVITY_SUB]
    vy = wp.max(vy, -1000 * c[L.FALL_LIMIT])
    if s[i, L.DASH] > 0:
        vy = 0
    tx = 1000 * s[i, L.X] + s[i, L.X_REM] + dx
    ty = 1000 * s[i, L.Y] + s[i, L.Y_REM] + vy
    x = wp.clamp(tx, 1000 * c[L.PLAYER_HALF], 1000 * (c[L.WIDTH] - c[L.PLAYER_HALF]))
    y = wp.clamp(ty, 0, 1000 * (c[L.HEIGHT] - c[L.PLAYER_H]))
    xx = (x + 500) // 1000
    yy = (y + 500) // 1000
    floor = int(0)
    if c[L.FLAT] == 0:
        for j in range(2):
            b = L.LEDGE1_LEFT + 3 * j
            top = c[b + 2]
            if (
                s[i, L.Y] >= top
                and yy <= top
                and xx + c[L.PLAYER_HALF] >= c[b]
                and xx - c[L.PLAYER_HALF] <= c[b + 1]
            ):
                floor = wp.max(floor, top)
    if yy <= floor:
        yy = floor
        y = 1000 * yy
        vy = 0
        s[i, L.GROUND] = 1
        s[i, L.JUMPS] = 2
    else:
        s[i, L.GROUND] = 0
        s[i, L.JUMPS] = wp.min(s[i, L.JUMPS], 1)
        if y != ty:
            vy = 0
    s[i, L.VX] = xx - s[i, L.X]
    s[i, L.VY] = ((wp.abs(vy) + 500) // 1000) * (1 if vy >= 0 else -1)
    s[i, L.X] = xx
    s[i, L.Y] = yy
    s[i, L.X_REM] = x - xx * 1000
    s[i, L.Y_REM] = y - yy * 1000
    s[i, L.VY_REM] = vy - s[i, L.VY] * 1000


@wp.func
def move(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), d: int):
    h = c[L.PLAYER_HALF]
    vx = s[i, L.VX]
    vy = s[i, L.VY]
    if s[i, L.DASH] > 0:
        vx = s[i, L.FACE] * c[L.DASH_SPEED]
        vy = 0
    else:
        limit = c[L.SPEED]
        if d != 0:
            vx = wp.clamp(vx + d * c[L.ACCEL], -limit, limit)
        else:
            vx -= wp.clamp(vx, -c[L.DRAG], c[L.DRAG])
        vy = wp.max(vy - c[L.GRAVITY], -c[L.FALL_LIMIT])
    x = wp.clamp(s[i, L.X] + vx, h, c[L.WIDTH] - h)
    if x != s[i, L.X] + vx:
        vx = 0
    last = s[i, L.Y]
    y = last + vy
    floor = int(0)
    for j in range(2):
        b = L.LEDGE1_LEFT + 3 * j
        top = c[b + 2]
        if c[L.FLAT] == 0 and last >= top and y <= top and x + h >= c[b] and x - h <= c[b + 1]:
            floor = wp.max(floor, top)
    if y <= floor:
        y = floor
        vy = 0
        s[i, L.GROUND] = 1
        s[i, L.JUMPS] = 2
    else:
        s[i, L.GROUND] = 0
        s[i, L.JUMPS] = wp.min(s[i, L.JUMPS], 1)
        if y >= c[L.HEIGHT] - c[L.PLAYER_H]:
            y = c[L.HEIGHT] - c[L.PLAYER_H]
            vy = wp.min(vy, 0)
    s[i, L.X] = x
    s[i, L.Y] = y
    s[i, L.VX] = vx
    s[i, L.VY] = vy


@wp.func
def strike(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int)):
    if s[i, L.MOVE] != 0:
        # Both move records have the same wind/live/end/reach/height/damage layout.
        b = L.ATK_WIND if s[i, L.MOVE] == 1 else L.SKILL_WIND
        left = s[i, L.LEFT]
        end = c[b + 2]
        if left > end and left <= end + c[b + 1] and s[i, L.CONNECTED] == 0:
            dist = (s[i, L.BX] - s[i, L.X]) * s[i, L.FACE]
            if (
                dist >= -c[L.BOSS_HALF]
                and dist <= c[b + 3] + c[L.BOSS_HALF]
                and 2 * s[i, L.Y] + c[L.PLAYER_H] <= 2 * c[L.BOSS_H] + c[b + 4]
            ):
                s[i, L.BHP] = wp.max(0, s[i, L.BHP] - c[b + 5])
                s[i, L.CONNECTED] = 1
        s[i, L.LEFT] = left - 1
        if left == 1:
            s[i, L.MOVE] = 0
            s[i, L.CONNECTED] = 0


@wp.func
def hurt(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), dmg: int):
    s[i, L.HP] = wp.max(0, s[i, L.HP] - dmg)
    s[i, L.SAFE] = c[L.HURT_SAFE]


@wp.func
def volley(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int)):
    emitted = int(0)
    for j in range(L.SLOTS):
        b = L.SHOTS + j * L.STRIDE
        if s[i, b + 4] == 0 and emitted < c[L.SHOT_COUNT]:
            s[i, b] = s[i, L.BX]
            s[i, b + 1] = c[L.SHOT_Y]
            s[i, b + 2] = s[i, L.DIR] * c[L.SHOT_SPEED]
            s[i, b + 3] = c[L.SHOT_VY] + emitted * c[L.SHOT_SPREAD]
            s[i, b + 4] = c[L.SHOT_TTL]
            emitted += 1


@wp.func
def boss(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int)):
    phase = s[i, L.PHASE]
    t = s[i, L.TIMER] - 1
    pattern = s[i, L.PATTERN]
    s[i, L.BVX] = 0
    if phase == 0:
        delta = s[i, L.X] - s[i, L.BX]
        direction = 1 if delta >= 0 else -1
        s[i, L.DIR] = direction
        speed = wp.clamp(wp.abs(delta) - c[L.STAND_OFF], 0, c[L.BOSS_SPEED])
        bx = wp.clamp(s[i, L.BX] + direction * speed, c[L.BOSS_HALF], c[L.WIDTH] - c[L.BOSS_HALF])
        s[i, L.BVX] = bx - s[i, L.BX]
        s[i, L.BX] = bx
        if t == 0:
            phase = 1
            # Select a feasible pattern. Close quarters add a directional swipe.
            choices = 3 if wp.abs(delta) <= c[L.SWIPE_REACH] + c[L.PLAYER_HALF] else 2
            pattern = 1 + draw(s, i, choices)
            s[i, L.TARGET] = s[i, L.X]
            s[i, L.HIT] = 0
            t = c[L.SWIPE_WIND]
            if pattern == 1:
                t = c[L.VOLLEY_WIND]
            elif pattern == 2:
                t = c[L.PILLAR_WIND]
    elif phase == 1:
        if t == 0:
            phase = 2
            t = c[L.SWIPE_LIVE]
            if pattern == 1:
                t = c[L.VOLLEY_LIVE]
            elif pattern == 2:
                t = c[L.PILLAR_LIVE]
    elif phase == 2:
        if pattern == 1:
            if s[i, L.HIT] == 0:
                volley(s, i, c)
                s[i, L.HIT] = 1
        elif s[i, L.SAFE] == 0 and s[i, L.HIT] == 0:
            delta = (s[i, L.X] - s[i, L.BX]) * s[i, L.DIR]
            h = c[L.PLAYER_HALF]
            if pattern == 2:
                if (
                    wp.abs(s[i, L.X] - s[i, L.TARGET]) <= h + c[L.PILLAR_HALF]
                    and s[i, L.Y] <= c[L.PILLAR_H]
                ):
                    hurt(s, i, c, c[L.PILLAR_DMG])
                    s[i, L.HIT] = 1
            elif delta >= -h and delta <= h + c[L.SWIPE_REACH] and s[i, L.Y] <= c[L.SWIPE_H]:
                hurt(s, i, c, c[L.SWIPE_DMG])
                s[i, L.HIT] = 1
        if t == 0:
            phase = 3
            t = c[L.RECOVER_TICKS]
    elif t == 0:
        phase = 0
        pattern = 0
        s[i, L.HIT] = 0
        s[i, L.TARGET] = 0
        t = c[L.CHASE_TICKS] + draw(s, i, c[L.CHASE_JITTER] + 1)
    s[i, L.TIMER] = t
    s[i, L.PHASE] = phase
    s[i, L.PATTERN] = pattern


@wp.func
def swept(x: int, y: int, dx: int, dy: int, w: int, bottom: int, top: int):
    # Relative-motion segment vs expanded AABB. The three separating axes are
    # horizontal, vertical, and the segment normal. Integer math includes grazing.
    if wp.min(x, x + dx) > w or wp.max(x, x + dx) < -w:
        return False
    if wp.min(y, y + dy) > top or wp.max(y, y + dy) < bottom:
        return False
    cross = x * dy - y * dx
    return wp.abs(2 * cross + (bottom + top) * dx) <= 2 * w * wp.abs(dy) + (top - bottom) * wp.abs(
        dx
    )


@wp.func
def bullets(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), x0: int, y0: int):
    r = c[L.SHOT_HALF]
    for j in range(L.SLOTS):
        b = L.SHOTS + j * L.STRIDE
        ttl = s[i, b + 4]
        if ttl > 0:
            x = s[i, b]
            y = s[i, b + 1]
            dx = s[i, b + 2]
            dy = s[i, b + 3]
            ttl -= 1
            if s[i, L.SAFE] == 0 and swept(
                x - x0,
                y - y0,
                dx - (s[i, L.X] - x0),
                dy - (s[i, L.Y] - y0),
                c[L.PLAYER_HALF] + r,
                -r,
                c[L.PLAYER_H] + r,
            ):
                hurt(s, i, c, c[L.SHOT_DMG])
                ttl = 0
            if (
                ttl == 0
                or x + dx < -r
                or x + dx > c[L.WIDTH] + r
                or y + dy < -r
                or y + dy > c[L.HEIGHT] + r
            ):
                for k in range(L.STRIDE):
                    s[i, b + k] = 0
            else:
                s[i, b] = x + dx
                s[i, b + 1] = y + dy
                s[i, b + 4] = ttl


@wp.func
def tick(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), d: int):
    x0 = s[i, L.X]
    y0 = s[i, L.Y]
    if c[L.MOTION_V2] != 0:
        if c[L.COMBAT] != 0 and (s[i, L.MODE] == 4 or s[i, L.MODE] == 5):
            s[i, L.VY] = 0
            s[i, L.VY_REM] = 0
            s[i, L.VX] = 0
        else:
            impulse(s, i, c, d)
        if s[i, L.COMBO] > 0:
            s[i, L.COMBO] -= 1
            if s[i, L.COMBO] == 0:
                s[i, L.DCD] = c[L.DASH_CD]
    else:
        move(s, i, c, d)
    if c[L.COMBAT] != 0:
        B.offense(s, i, c)
        B.threats(s, i, c)
    elif c[L.FLAT] == 0:
        strike(s, i, c)
    # Player wins ties. An already defeated boss cannot attack or deal damage.
    if c[L.COMBAT] == 0 and c[L.FLAT] == 0 and s[i, L.BHP] > 0:
        boss(s, i, c)
        bullets(s, i, c, x0, y0)
    if s[i, L.DASH] == 1:
        s[i, L.VX] = 0
    for k in range(L.DASH, L.SCD + 1):
        if k == L.SCD and c[L.COMBAT] != 0:
            continue
        s[i, k] = wp.max(0, s[i, k] - 1)
    s[i, L.T] += 1
    s[i, L.TOTAL] = (s[i, L.TOTAL] + 1) & 1073741823


@wp.func
def encode(
    s: wp.array2d(dtype=int),
    i: int,
    out: wp.array2d(dtype=float),
    scale: wp.array(dtype=float),
    offset: int,
):
    for k in range(L.OBS):
        out[i, offset + k] = float(s[i, L.T + k]) * scale[k]


@wp.kernel
def advance(
    s: wp.array2d(dtype=int),
    c: wp.array(dtype=int),
    scale: wp.array(dtype=float),
    actions: wp.array(dtype=wp.int64),
    out: wp.array2d(dtype=float),
    flags: wp.array2d(dtype=wp.bool),
    metrics: wp.array2d(dtype=int),
    selected: wp.array(dtype=wp.bool),
    op: int,
    seed: int,
    repeat: int,
):
    i = wp.tid()
    won = bool(False)
    rejected = False
    terminal = bool(False)
    timeout = bool(False)
    frames = int(0)
    deal = 0
    lost = 0
    reward = 0
    for k in range(3, L.METRICS):
        metrics[i, k] = 0
    if flags[i, L.TERMINATED] or flags[i, L.TRUNCATED]:
        for j in range(L.OBS):
            out[i, L.OBS + j] = 0.0
    if op == 0:
        action = actions[i]
        a = 0
        limit = L.BATTLE_ACTIONS if c[L.COMBAT] != 0 else L.ACTIONS
        if action >= wp.int64(0) and action < wp.int64(limit):
            a = int(action)
        else:
            rejected = True
        button = 0
        if c[L.MOTION_V2] != 0 and a >= 3 and a < 9:
            button = 1 if a < 6 else 2
        d = int(0)
        if c[L.COMBAT] == 0:
            if rejected or not legal(s, i, c, a) or (c[L.FLAT] != 0 and a >= 9):
                a = a % 3 if button > 0 and s[i, L.MOVE] == 0 else 0
                rejected = True
            d = begin(s, i, c, a)
            s[i, L.BUTTON] = button
        else:
            need = B.group_bits(a // 3)
            if (need & B.available(s, i, c)) != need:
                rejected = True
        if rejected:
            reward -= c[L.COST_ILLEGAL]
        hp = s[i, L.HP]
        bhp = s[i, L.BHP] + s[i, L.HP2]
        for _step in range(repeat):
            if c[L.COMBAT] != 0:
                for k in range(10):
                    s[i, L.E_BEGIN + k] = 0
                held = 0 if (B.group_bits(a // 3) & 2) != 0 else a % 3
                cmd = B.choose(s, i, c, a if _step == 0 else held)
                walk = begin(s, i, c, cmd)
                s[i, L.BUTTON] = cmd // 3
                tick(s, i, c, walk)
                for k in range(10):
                    evt = s[i, L.E_BEGIN + k]
                    if evt != 0:
                        metrics[i, 3 + k] = evt
            else:
                if _step > 0:
                    s[i, L.BUTTON] = 0
                tick(s, i, c, 0 if _step > 0 and rejected and button == 2 else d)
            frames += 1
            won = s[i, L.BHP] == 0 and s[i, L.HP2] == 0
            terminal = won or s[i, L.HP] == 0
            timeout = s[i, L.T] >= c[L.HORIZON] and not terminal
            if terminal or timeout:
                break
        deal = bhp - s[i, L.BHP] - s[i, L.HP2]
        lost = hp - s[i, L.HP]
        reward += deal * c[L.REWARD_DEAL] - lost * c[L.COST_HIT]
        if terminal:
            reward += c[L.BONUS_WIN] if won else -c[L.COST_LOSE]
        if terminal or timeout:
            encode(s, i, out, scale, L.OBS)
            spawn(s, i, c, -1)
    elif op == 1 or (op == 2 and selected[i]):
        spawn(s, i, c, seed)
    encode(s, i, out, scale, 0)
    out[i, 2 * L.OBS] = float(reward) * 0.001
    if c[L.COMBAT] != 0:
        avail = B.available(s, i, c)
        for g in range(32):
            bits = B.group_bits(g)
            enabled = (bits & avail) == bits
            for h in range(3):
                flags[i, 3 * g + h] = enabled
    else:
        for k in range(L.ACTIONS):
            flags[i, k] = legal(s, i, c, k) and (c[L.FLAT] == 0 or k < 9)
    flags[i, L.TERMINATED] = terminal
    flags[i, L.TRUNCATED] = timeout
    flags[i, L.REJECTED] = rejected
    flags[i, L.WON] = won
    metrics[i, 0] = frames
    metrics[i, 1] = deal
    metrics[i, 2] = lost
