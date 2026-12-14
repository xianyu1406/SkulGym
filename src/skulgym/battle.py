"""Integer combat state machine. All ages count completed actor ticks.
The only inputs are button levels, calibrated tables and the current world state.
"""

import warp as wp

from . import layout as L

wp.set_module_options({"enable_backward": False})


@wp.func
def group_bits(group: int):
    # First six groups preserve the original direction triplets.
    if group == 0:
        return 0
    if group <= 5:
        return 1 << (group - 1)
    if group <= 9:
        return group - 3 if group == 6 else group - 2
    if group <= 16:
        return group - 1
    return group


@wp.func
def available(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int)):
    if s[i, L.STUN] > 0 or s[i, L.HITSTOP] > 0:
        return 0
    mode = s[i, L.MODE]
    age = s[i, L.AGE]
    bits = int(0)
    can = mode == 0 or (mode < 3 and age >= c[L.JUMP_CANCEL])
    if can and s[i, L.JUMPS] > 0:
        bits = bits | 1
    if s[i, L.DCD] == 0 and (
        mode == 0
        or mode == 3
        or (mode < 3 and age >= c[L.DASH_CANCEL])
        or (mode == 4 and age >= c[L.THROW_CANCEL])
    ):
        bits = bits | 2
    swing = mode == 0 and (
        s[i, L.DASH] == 0 or c[L.DASH_TICKS] - s[i, L.DASH] >= c[L.ATTACK_CANCEL]
    )
    if mode == 1 or mode == 2:
        chain = c[L.CHAIN_A] if mode == 1 else c[L.CHAIN_B]
        swing = age >= chain - (c[L.BUFFER_TICKS] if mode == 1 else c[L.B_BUFFER]) and age < (
            c[L.A_TICKS] if mode == 1 else c[L.B_TICKS]
        )
    if swing:
        bits = bits | 4
    if s[i, L.SCD] == 0 and (mode == 0 or mode == 3 or (mode < 3 and age >= c[L.SKILL_CANCEL])):
        bits = bits | 8
    if (
        s[i, L.HEAD] > 0
        and s[i, L.CD2] == 0
        and s[i, L.BOTTOM] == 0
        and not (mode == 4 and age == c[L.THROW_TICKS])
    ):
        bits = bits | 16
    return bits & (~s[i, L.HELD])


@wp.func
def choose(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), a: int):
    # Return a locomotion command to the shared movement integrator.
    h = a % 3
    d = int(h == 2) - int(h == 1)
    bits = group_bits(a // 3)
    take = bits & available(s, i, c)
    if (take & 4) != 0 and (take & 2) == 0:
        take = 4
    s[i, L.HELD] = bits
    mode = s[i, L.MODE]
    age = s[i, L.AGE]
    next_move = int(0)
    command = h
    if (take & 2) != 0:
        command = 6 + h
    elif (take & 1) != 0:
        command = 3 + h
    elif (take & 16) != 0:
        next_move = 5
    elif (take & 8) != 0:
        next_move = 4
    elif (take & 4) != 0:
        if mode == 1 or mode == 2:
            s[i, L.QUEUE] = 1
            s[i, L.E_BUFFER] = 1
        else:
            next_move = 1 if s[i, L.GROUND] != 0 else 3
    if command >= 3:
        if mode != 0:
            s[i, L.E_END] = -mode if s[i, L.LEFT] > 0 else mode
        s[i, L.E_BEGIN] = 6 if command < 6 else 7
        s[i, L.MODE] = 0
        s[i, L.QUEUE] = 0
        s[i, L.SERIAL] += 1
        return command
    if next_move == 0 and s[i, L.QUEUE] != 0:
        if mode == 1 and age >= c[L.CHAIN_A]:
            next_move = 2
        elif mode == 2 and age >= c[L.CHAIN_B]:
            next_move = 1
    if mode != 0 and s[i, L.LEFT] == 0:
        s[i, L.E_END] = mode
        mode = 0
        s[i, L.MODE] = 0
        s[i, L.QUEUE] = 0
    if next_move != 0:
        if mode != 0:
            s[i, L.E_END] = -mode
        s[i, L.MODE] = next_move
        s[i, L.AGE] = 0
        s[i, L.QUEUE] = 0
        s[i, L.SERIAL] += 1
        s[i, L.E_BEGIN] = next_move
        s[i, L.LOCK_DIR] = s[i, L.INTENT]
        s[i, L.FACE] = s[i, L.LOCK_DIR]
        s[i, L.ROOT_MOVE] = 0
        if s[i, L.DASH] > 0:
            s[i, L.TRAIL] = s[i, L.DASH]
            s[i, L.DASH] = 0
        if next_move <= 3:
            s[i, L.LEFT] = c[L.A_TICKS + 7 * (next_move - 1)]
        elif next_move == 4:
            s[i, L.LEFT] = c[L.THROW_TICKS]
            s[i, L.SCD] = c[L.SKILL_CD]
        else:
            s[i, L.LEFT] = c[L.RECALL_TICKS]
            s[i, L.CD2] = c[L.RECALL_CD]
            s[i, L.SCD] = 0
            s[i, L.X] = s[i, L.HEAD_X]
            s[i, L.Y] = s[i, L.HEAD_Y] if s[i, L.Y] > 0 or s[i, L.HEAD_Y] > 1500 else 30
            s[i, L.X_REM] = 0
            s[i, L.Y_REM] = 0
            s[i, L.HEAD] = 0
            s[i, L.GROUND] = 0
        mode = next_move
    if mode != 0 and d != 0:
        s[i, L.INTENT] = d
    if mode == 0 or (mode == 3 and s[i, L.GROUND] == 0):
        return h if s[i, L.STUN] == 0 else 0
    if mode < 3 and s[i, L.AGE] == 5 and d == s[i, L.LOCK_DIR]:
        s[i, L.ROOT_MOVE] = 1
    return 0


@wp.func
def shift(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), dx: int):
    s[i, L.X] = wp.clamp(s[i, L.X] + dx, c[L.PLAYER_HALF], c[L.WIDTH] - c[L.PLAYER_HALF])


@wp.func
def deal(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), slot: int, dmg: int):
    idx = L.BHP if slot == 0 else L.HP2
    # Local deterministic damage stream. Never consumes policy RNG.
    seed = s[i, L.RNG]
    seed = (seed * 16807 if seed < 100000 else (seed % 100000) * 16807) % 1073741823
    s[i, L.RNG] = seed + 1
    amount = dmg
    if seed % 1000 < c[L.CRIT_PERMILLE]:
        amount = amount * 2
        s[i, L.E_CRIT] = s[i, L.E_CRIT] | (1 << slot)
    s[i, idx] = wp.max(0, s[i, idx] - amount)
    s[i, L.E_HIT] = s[i, L.E_HIT] | (1 << slot)


@wp.func
def offense(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int)):
    m = s[i, L.MODE]
    s[i, L.MOVE] = m
    if m != 0:
        s[i, L.AGE] += 1
        s[i, L.LEFT] -= 1
        s[i, L.FACE] = s[i, L.LOCK_DIR]
    age = s[i, L.AGE]
    face = s[i, L.LOCK_DIR]
    cast = int(0)
    if m >= 1 and m <= 3:
        b = L.A_TICKS + 7 * (m - 1)
        if m < 3 and s[i, L.ROOT_MOVE] != 0 and age >= 7 and age <= 11:
            stride = (
                211
                if age == 7
                else 141
                if age == 8
                else 86
                if age == 9
                else 44
                if age == 10
                else 16
            )
            shift(s, i, c, face * stride)
        if age == c[b + 1] and (m != 3 or s[i, L.GROUND] == 0):
            s[i, L.E_CAST] = m
            cast = b
    if m == 4 and age == c[L.FIRE_AT]:
        s[i, L.HEAD] = 1
        s[i, L.HEAD_X] = s[i, L.X]
        s[i, L.HEAD_Y] = s[i, L.Y] + c[L.HEAD_Y0]
        s[i, L.HEAD_DIR] = face
        s[i, L.TUMBLE_X] = 42000 * face
        s[i, L.TUMBLE_Y] = 108000
        s[i, L.RECALL] = 0
        s[i, L.E_FIRE] = s[i, L.SERIAL]
    if s[i, L.HEAD] > 0:
        f = s[i, L.HEAD]
        if f <= c[L.HEAD_FLIGHT]:
            # Measured piecewise deceleration, then constant displacement.
            q = wp.min(f, 18)
            distance = (q * 144 - q * (q + 1)) * 1000
            target = (distance + 216) // 432 + wp.max(0, f - 18) * 250
            shift_head = target - s[i, L.RECALL]
            s[i, L.HEAD_X] = wp.clamp(
                s[i, L.HEAD_X] + s[i, L.HEAD_DIR] * shift_head,
                c[L.PLAYER_HALF],
                c[L.WIDTH] - c[L.PLAYER_HALF],
            )
            s[i, L.RECALL] = target
        else:
            # Loose head. Drag and bounce come from the dominant trajectory.
            vx = s[i, L.TUMBLE_X]
            vy = s[i, L.TUMBLE_Y]
            s[i, L.HEAD_X] = wp.clamp(
                s[i, L.HEAD_X] + (wp.abs(vx) + 500) // 1000 * (1 if vx >= 0 else -1),
                c[L.PLAYER_HALF],
                c[L.WIDTH] - c[L.PLAYER_HALF],
            )
            y = s[i, L.HEAD_Y] + (wp.abs(vy) + 500) // 1000 * (1 if vy >= 0 else -1)
            if y <= 196:
                y = 196
                vy = wp.abs(vy) * 36 // 100
                vx = ((wp.abs(vx) * 38) // 100) * (1 if vx >= 0 else -1)
            s[i, L.HEAD_Y] = y
            s[i, L.TUMBLE_X] = ((wp.abs(vx) * 983) // 1000) * (1 if vx >= 0 else -1)
            s[i, L.TUMBLE_Y] = ((wp.abs(vy) * 983) // 1000) * (1 if vy >= 0 else -1) - 7600
        s[i, L.HEAD] += 1
    if c[L.COMBAT] > 1:
        for slot in range(2):
            idx = L.BHP if slot == 0 else L.HP2
            if slot < c[L.TARGETS] and s[i, idx] > 0:
                bx = s[i, L.BX] if slot == 0 else s[i, L.X2]
                by = s[i, L.BY] if slot == 0 else s[i, L.Y2]
                w = s[i, L.W1] if slot == 0 else s[i, L.W2]
                h = s[i, L.H1] if slot == 0 else s[i, L.H2]
                if cast > 0:
                    x = (bx - s[i, L.X]) * face
                    y = by - s[i, L.Y]
                    if (
                        x + w >= -c[cast + 2]
                        and x - w <= c[cast + 5]
                        and y + h >= -c[cast + 3]
                        and y <= c[cast + 4]
                    ):
                        deal(s, i, c, slot, c[cast + 6])
                if s[i, L.HEAD] > 1 and s[i, L.HEAD] <= c[L.HEAD_FLIGHT] + 1:
                    r = c[L.HEAD_RADIUS]
                    if (
                        wp.abs(bx - s[i, L.HEAD_X]) <= w + r
                        and by - r <= s[i, L.HEAD_Y]
                        and s[i, L.HEAD_Y] <= by + h + r
                    ):
                        deal(s, i, c, slot, c[L.HEAD_DAMAGE])
                        s[i, L.HEAD] = c[L.HEAD_FLIGHT] + 2
                        s[i, L.TUMBLE_X] = -7000 * s[i, L.HEAD_DIR]
                        s[i, L.TUMBLE_Y] = 185000
    if s[i, L.SCD] > 0 and s[i, L.MODE] != 5:
        s[i, L.SCD] -= 1
        if s[i, L.SCD] == 0:
            s[i, L.HEAD] = 0
    # At a 3s recast the observed float timer retains a positive remainder
    # at tick 180. Readiness returns at the next gate, independent of its display.
    s[i, L.BOTTOM] = int(s[i, L.CD2] == 1)
    s[i, L.CD2] = wp.max(0, s[i, L.CD2] - 1)


@wp.func
def incoming(
    s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int), direction: int, amount: int, kind: int
):
    s[i, L.E_ATTEMPT] = s[i, L.E_ATTEMPT] | kind
    if s[i, L.SAFE] > 0:
        s[i, L.E_EVADE] = s[i, L.E_EVADE] | kind
    elif s[i, L.PROTECT] == 0:
        s[i, L.HP] = wp.max(0, s[i, L.HP] - amount)
        s[i, L.E_HURT] = s[i, L.E_HURT] | kind
        s[i, L.PUSH_T] = 1
        s[i, L.PUSH_D] = direction
        s[i, L.STUN] = c[L.STAGGER]
        s[i, L.PROTECT] = c[L.PROTECTION]


@wp.func
def threats(s: wp.array2d(dtype=int), i: int, c: wp.array(dtype=int)):
    if s[i, L.PUSH_T] > 0:
        t = s[i, L.PUSH_T]
        dx = (
            0
            if t == 1
            else 298
            if t == 2
            else 232
            if t == 3
            else 174
            if t == 4
            else 125
            if t == 5
            else 83
            if t == 6
            else 51
            if t == 7
            else 26
            if t == 8
            else 10
            if t == 9
            else 1
        )
        shift(s, i, c, dx * s[i, L.PUSH_D])
        s[i, L.PUSH_T] = 0 if t == 10 else t + 1
    s[i, L.STUN] = wp.max(0, s[i, L.STUN] - 1)
    s[i, L.PROTECT] = wp.max(0, s[i, L.PROTECT] - 1)
    if c[L.COMBAT] == 3:
        # Local Ent approximation: aggro, approach, windup, one box, recovery.
        if s[i, L.X] >= s[i, L.BX] - 250 or s[i, L.TGT2_VX] > 0:
            s[i, L.TGT2_VX] += 1
        for slot in range(2):
            ix = L.BX if slot == 0 else L.X2
            timer = L.ENEMY_T if slot == 0 else L.ENEMY2_T
            facing = L.ENEMY_D if slot == 0 else L.SOURCE_ID
            hp = L.BHP if slot == 0 else L.HP2
            if slot < c[L.TARGETS] and s[i, hp] > 0:
                dx = s[i, L.X] - s[i, ix]
                direction = 1 if dx >= 0 else -1
                if s[i, timer] == 0:
                    if (
                        wp.abs(dx) < c[L.ENEMY_RANGE]
                        and s[i, L.T] >= c[L.CHASE_TICKS]
                        and s[i, L.TGT2_VX] > 0
                    ):
                        if wp.abs(dx) <= c[L.ENT_REACH] and (
                            slot == 1 or s[i, L.TGT2_VX] > c[L.ENT_DELAY] + 1
                        ):
                            s[i, timer] = c[L.ENEMY_PERIOD]
                            s[i, facing] = direction
                        elif wp.abs(dx) > c[L.ENT_REACH]:
                            s[i, ix] += direction * c[L.BOSS_SPEED]
                else:
                    s[i, timer] -= 1
                    if s[i, timer] == c[L.ENEMY_PERIOD] - c[L.ENEMY_WIND]:
                        sign = s[i, facing]
                        s[i, ix] += sign * 200
                        dist = (s[i, L.X] - s[i, ix]) * sign
                        if (
                            dist >= -c[L.ENEMY_BACK] - c[L.PLAYER_HALF]
                            and dist <= c[L.ENEMY_REACH] + c[L.PLAYER_HALF]
                            and s[i, L.Y] <= c[L.ENEMY_HEIGHT]
                        ):
                            incoming(s, i, c, sign, c[L.SWIPE_DMG], 1)
    if c[L.COMBAT] == 4 and s[i, L.BHP] > 0:
        speed = wp.abs(s[i, L.TGT_VX])
        if speed == 0:
            speed = 55750
        gap = s[i, L.BX] - s[i, L.X]
        if s[i, L.ENEMY_T] > 0:
            s[i, L.ENEMY_T] -= 1
            if s[i, L.ENEMY_T] == c[L.ENEMY_PERIOD] - c[L.ENEMY_WIND]:
                s[i, L.ARROW_D] = 1 if gap <= 0 else -1
                s[i, L.ARROW_X] = s[i, L.BX] + s[i, L.ARROW_D] * c[L.RELEASE_OFFSET]
                s[i, L.ARROW_Y] = c[L.BOLT_Y]
                s[i, L.ARROW_T] = c[L.SHOT_TTL]
        elif s[i, L.TGT2_VX] > 0:
            s[i, L.TGT2_VX] -= 1
        elif s[i, L.PATTERN] == 0 and s[i, L.BX] <= c[L.SPAWN_X] + c[L.PATROL_EDGE]:
            s[i, L.PATTERN] = 1
            s[i, L.TGT2_VX] = c[L.PATROL_WAIT] - 1
        elif wp.abs(gap) <= c[L.ARCHER_RANGE]:
            s[i, L.ENEMY_T] = c[L.ENEMY_PERIOD]
        else:
            if gap <= c[L.ARCHER_ALERT] or s[i, L.PATTERN] == 1:
                s[i, L.PATTERN] = 1
                speed = speed * 13 // 10
            xfine = s[i, L.BX] * 1000 + s[i, L.TEMPORARY] - speed
            s[i, L.BX] = (xfine + 500) // 1000
            s[i, L.TEMPORARY] = xfine - s[i, L.BX] * 1000
    if s[i, L.ARROW_T] > 0:
        old = s[i, L.ARROW_X]
        x = old + s[i, L.ARROW_D] * c[L.BOLT_SPEED]
        s[i, L.ARROW_X] = x
        s[i, L.ARROW_T] -= 1
        pad = c[L.BOLT_RADIUS] + c[L.PLAYER_HALF]
        y = s[i, L.ARROW_Y] - s[i, L.Y]
        if (
            wp.min(x, old) <= s[i, L.X] + pad
            and wp.max(x, old) >= s[i, L.X] - pad
            and y >= -c[L.BOLT_RADIUS]
            and y <= c[L.PLAYER_H] + c[L.BOLT_RADIUS]
        ):
            incoming(s, i, c, s[i, L.ARROW_D], c[L.BOLT_DAMAGE], 2)
            s[i, L.ARROW_T] = 0
