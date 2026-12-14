//! Independent CPU implementation of the V3 actor and damage state machines.
use crate::arena::{Config, State};
use crate::layout::*;

pub fn bits(a: i64) -> i32 {
    const CODES: [i32; 32] = [
        0, 1, 2, 4, 8, 16, 3, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 23, 24,
        25, 26, 27, 28, 29, 30, 31,
    ];
    CODES[(a / 3) as usize]
}
pub fn available(s: &State, c: &Config) -> i32 {
    if s[STUN] > 0 || s[HITSTOP] > 0 {
        return 0;
    }
    let (m, n) = (s[MODE], s[AGE]);
    let mut allowed = 0;
    if s[JUMPS] > 0 && (m == 0 || (m < 3 && n >= c[JUMP_CANCEL])) {
        allowed |= 1
    }
    if s[DCD] == 0
        && (m == 0 || m == 3 || (m < 3 && n >= c[DASH_CANCEL]) || (m == 4 && n >= c[THROW_CANCEL]))
    {
        allowed |= 2
    }
    let swing = match m {
        0 => s[DASH] == 0 || c[DASH_TICKS] - s[DASH] >= c[ATTACK_CANCEL],
        1 => n >= c[CHAIN_A] - c[BUFFER_TICKS] && n < c[A_TICKS],
        2 => n >= c[CHAIN_B] - c[B_BUFFER] && n < c[B_TICKS],
        _ => false,
    };
    if swing {
        allowed |= 4
    }
    if s[SCD] == 0 && (m == 0 || m == 3 || (m < 3 && n >= c[SKILL_CANCEL])) {
        allowed |= 8
    }
    if s[HEAD] > 0 && s[CD2] == 0 && s[BOTTOM] == 0 && !(m == 4 && n == c[THROW_TICKS]) {
        allowed |= 16
    }
    allowed & !s[HELD]
}
pub fn choose(s: &mut State, c: &Config, a: i64) -> i64 {
    let h = a % 3;
    let d = [0, -1, 1][h as usize];
    let take = bits(a) & available(s, c);
    let take = if take & 4 != 0 && take & 2 == 0 {
        4
    } else {
        take
    };
    s[HELD] = bits(a);
    let mut m = s[MODE];
    let age = s[AGE];
    if take & 3 != 0 {
        let cmd = if take & 2 != 0 { 6 + h } else { 3 + h };
        s[E_END] = if s[LEFT] > 0 { -m } else { m };
        s[E_BEGIN] = if cmd < 6 { 6 } else { 7 };
        s[MODE] = 0;
        s[QUEUE] = 0;
        s[SERIAL] += 1;
        return cmd;
    }
    let mut next = 0;
    if take & 16 != 0 {
        next = 5;
    } else if take & 8 != 0 {
        next = 4;
    } else if take & 4 != 0 {
        if m == 1 || m == 2 {
            s[QUEUE] = 1;
            s[E_BUFFER] = 1;
        } else {
            next = if s[GROUND] != 0 { 1 } else { 3 };
        }
    }
    if next == 0 && s[QUEUE] != 0 {
        if m == 1 && age >= c[CHAIN_A] {
            next = 2;
        } else if m == 2 && age >= c[CHAIN_B] {
            next = 1;
        }
    }
    if m != 0 && s[LEFT] == 0 {
        s[E_END] = m;
        m = 0;
        s[MODE] = 0;
        s[QUEUE] = 0;
    }
    if next != 0 {
        if m != 0 {
            s[E_END] = -m;
        }
        s[MODE] = next;
        s[AGE] = 0;
        s[QUEUE] = 0;
        s[SERIAL] += 1;
        s[E_BEGIN] = next;
        s[LOCK_DIR] = s[INTENT];
        s[FACE] = s[LOCK_DIR];
        s[ROOT_MOVE] = 0;
        if s[DASH] > 0 {
            s[TRAIL] = s[DASH];
            s[DASH] = 0;
        }
        if next <= 3 {
            s[LEFT] = c[A_TICKS + 7 * (next as usize - 1)];
        } else if next == 4 {
            s[LEFT] = c[THROW_TICKS];
            s[SCD] = c[SKILL_CD];
        } else {
            s[LEFT] = c[RECALL_TICKS];
            s[CD2] = c[RECALL_CD];
            s[SCD] = 0;
            s[X] = s[HEAD_X];
            s[Y] = if s[Y] > 0 || s[HEAD_Y] > 1500 {
                s[HEAD_Y]
            } else {
                30
            };
            s[X_REM] = 0;
            s[Y_REM] = 0;
            s[HEAD] = 0;
            s[GROUND] = 0;
        }
        m = next;
    }
    if m != 0 && d != 0 {
        s[INTENT] = d;
    }
    if m == 0 || (m == 3 && s[GROUND] == 0) {
        return if s[STUN] == 0 { h } else { 0 };
    }
    if m < 3 && s[AGE] == 5 && d == s[LOCK_DIR] {
        s[ROOT_MOVE] = 1;
    }
    0
}
fn shift(s: &mut State, c: &Config, dx: i32) {
    s[X] = (s[X] + dx).clamp(c[PLAYER_HALF], c[WIDTH] - c[PLAYER_HALF]);
}
fn deal(s: &mut State, c: &Config, slot: usize, damage: i32) {
    let hp = if slot == 0 { BHP } else { HP2 };
    let seed = (s[RNG] % 100000) * 16807 % 1073741823;
    s[RNG] = seed + 1;
    let crit = seed % 1000 < c[CRIT_PERMILLE];
    if crit {
        s[E_CRIT] |= 1 << slot;
    }
    s[hp] = (s[hp] - if crit { damage * 2 } else { damage }).max(0);
    s[E_HIT] |= 1 << slot;
}
pub fn offense(s: &mut State, c: &Config) {
    let m = s[MODE];
    s[MOVE] = m;
    if m != 0 {
        s[AGE] += 1;
        s[LEFT] -= 1;
        s[FACE] = s[LOCK_DIR];
    }
    let age = s[AGE];
    let face = s[LOCK_DIR];
    let mut cast = 0;
    if (1..=3).contains(&m) {
        let b = A_TICKS + 7 * (m as usize - 1);
        if m < 3 && s[ROOT_MOVE] != 0 && (7..=11).contains(&age) {
            shift(s, c, face * [211, 141, 86, 44, 16][(age - 7) as usize]);
        }
        if age == c[b + 1] && (m != 3 || s[GROUND] == 0) {
            s[E_CAST] = m;
            cast = b;
        }
    }
    if m == 4 && age == c[FIRE_AT] {
        s[HEAD] = 1;
        s[HEAD_X] = s[X];
        s[HEAD_Y] = s[Y] + c[HEAD_Y0];
        s[HEAD_DIR] = face;
        s[TUMBLE_X] = 42000 * face;
        s[TUMBLE_Y] = 108000;
        s[RECALL] = 0;
        s[E_FIRE] = s[SERIAL];
    }
    if s[HEAD] > 0 {
        let f = s[HEAD];
        if f <= c[HEAD_FLIGHT] {
            let q = f.min(18);
            let target = ((144 * q - q * (q + 1)) * 1000 + 216) / 432 + (f - 18).max(0) * 250;
            s[HEAD_X] = (s[HEAD_X] + s[HEAD_DIR] * (target - s[RECALL]))
                .clamp(c[PLAYER_HALF], c[WIDTH] - c[PLAYER_HALF]);
            s[RECALL] = target;
        } else {
            let mut vx = s[TUMBLE_X];
            let mut vy = s[TUMBLE_Y];
            s[HEAD_X] = (s[HEAD_X] + (vx.abs() + 500) / 1000 * vx.signum())
                .clamp(c[PLAYER_HALF], c[WIDTH] - c[PLAYER_HALF]);
            let mut y = s[HEAD_Y] + (vy.abs() + 500) / 1000 * vy.signum();
            if y <= 196 {
                y = 196;
                vy = vy.abs() * 36 / 100;
                vx = vx * 38 / 100;
            }
            s[HEAD_Y] = y;
            s[TUMBLE_X] = vx * 983 / 1000;
            s[TUMBLE_Y] = vy * 983 / 1000 - 7600;
        }
        s[HEAD] += 1;
    }
    if c[COMBAT] > 1 {
        for slot in 0..c[TARGETS] as usize {
            let (x, y, w, h, hp) = if slot == 0 {
                (s[BX], s[BY], s[W1], s[H1], s[BHP])
            } else {
                (s[X2], s[Y2], s[W2], s[H2], s[HP2])
            };
            if hp <= 0 {
                continue;
            }
            if cast != 0 {
                let dx = (x - s[X]) * face;
                let dy = y - s[Y];
                if dx + w >= -c[cast + 2]
                    && dx - w <= c[cast + 5]
                    && dy + h >= -c[cast + 3]
                    && dy <= c[cast + 4]
                {
                    deal(s, c, slot, c[cast + 6]);
                }
            }
            let r = c[HEAD_RADIUS];
            if s[HEAD] > 1
                && s[HEAD] <= c[HEAD_FLIGHT] + 1
                && (x - s[HEAD_X]).abs() <= w + r
                && y - r <= s[HEAD_Y]
                && s[HEAD_Y] <= y + h + r
            {
                deal(s, c, slot, c[HEAD_DAMAGE]);
                s[HEAD] = c[HEAD_FLIGHT] + 2;
                s[TUMBLE_X] = -7000 * s[HEAD_DIR];
                s[TUMBLE_Y] = 185000;
            }
        }
    }
    if s[SCD] > 0 && m != 5 {
        s[SCD] -= 1;
        if s[SCD] == 0 {
            s[HEAD] = 0;
        }
    }
    s[BOTTOM] = i32::from(s[CD2] == 1);
    s[CD2] = (s[CD2] - 1).max(0);
}
fn incoming(s: &mut State, c: &Config, dir: i32, amount: i32, kind: i32) {
    s[E_ATTEMPT] |= kind;
    if s[SAFE] > 0 {
        s[E_EVADE] |= kind;
    } else if s[PROTECT] == 0 {
        s[HP] = (s[HP] - amount).max(0);
        s[E_HURT] |= kind;
        s[PUSH_T] = 1;
        s[PUSH_D] = dir;
        s[STUN] = c[STAGGER];
        s[PROTECT] = c[PROTECTION];
    }
}
pub fn threats(s: &mut State, c: &Config) {
    if s[PUSH_T] > 0 {
        let t = s[PUSH_T];
        let dx = [0, 298, 232, 174, 125, 83, 51, 26, 10, 1][t as usize - 1];
        shift(s, c, dx * s[PUSH_D]);
        s[PUSH_T] = if t == 10 { 0 } else { t + 1 };
    }
    s[STUN] = (s[STUN] - 1).max(0);
    s[PROTECT] = (s[PROTECT] - 1).max(0);
    if c[COMBAT] == 3 {
        if s[X] >= s[BX] - 250 || s[TGT2_VX] > 0 {
            s[TGT2_VX] += 1;
        }
        for slot in 0..c[TARGETS] {
            let (ix, t, f, hp) = if slot == 0 {
                (BX, ENEMY_T, ENEMY_D, BHP)
            } else {
                (X2, ENEMY2_T, SOURCE_ID, HP2)
            };
            if s[hp] <= 0 {
                continue;
            }
            let dx = s[X] - s[ix];
            let dir = if dx >= 0 { 1 } else { -1 };
            if s[t] == 0 {
                if dx.abs() < c[ENEMY_RANGE] && s[T] >= c[CHASE_TICKS] && s[TGT2_VX] > 0 {
                    if dx.abs() <= c[ENT_REACH] && (slot == 1 || s[TGT2_VX] > c[ENT_DELAY] + 1) {
                        s[t] = c[ENEMY_PERIOD];
                        s[f] = dir;
                    } else if dx.abs() > c[ENT_REACH] {
                        s[ix] += dir * c[BOSS_SPEED];
                    }
                }
            } else {
                s[t] -= 1;
                if s[t] == c[ENEMY_PERIOD] - c[ENEMY_WIND] {
                    let sign = s[f];
                    s[ix] += sign * 200;
                    let dist = (s[X] - s[ix]) * sign;
                    if dist >= -c[ENEMY_BACK] - c[PLAYER_HALF]
                        && dist <= c[ENEMY_REACH] + c[PLAYER_HALF]
                        && s[Y] <= c[ENEMY_HEIGHT]
                    {
                        incoming(s, c, sign, c[SWIPE_DMG], 1);
                    }
                }
            }
        }
    }
    if c[COMBAT] == 4 && s[BHP] > 0 {
        let mut speed = if s[TGT_VX] == 0 {
            55750
        } else {
            s[TGT_VX].abs()
        };
        let gap = s[BX] - s[X];
        if s[ENEMY_T] > 0 {
            s[ENEMY_T] -= 1;
            if s[ENEMY_T] == c[ENEMY_PERIOD] - c[ENEMY_WIND] {
                s[ARROW_D] = if gap <= 0 { 1 } else { -1 };
                s[ARROW_X] = s[BX] + s[ARROW_D] * c[RELEASE_OFFSET];
                s[ARROW_Y] = c[BOLT_Y];
                s[ARROW_T] = c[SHOT_TTL];
            }
        } else if s[TGT2_VX] > 0 {
            s[TGT2_VX] -= 1;
        } else if s[PATTERN] == 0 && s[BX] <= c[SPAWN_X] + c[PATROL_EDGE] {
            s[PATTERN] = 1;
            s[TGT2_VX] = c[PATROL_WAIT] - 1;
        } else if gap.abs() <= c[ARCHER_RANGE] {
            s[ENEMY_T] = c[ENEMY_PERIOD];
        } else {
            if gap <= c[ARCHER_ALERT] || s[PATTERN] == 1 {
                s[PATTERN] = 1;
                speed = speed * 13 / 10;
            }
            let fine = s[BX] * 1000 + s[TEMPORARY] - speed;
            s[BX] = (fine + 500) / 1000;
            s[TEMPORARY] = fine - s[BX] * 1000;
        }
    }
    if s[ARROW_T] > 0 {
        let old = s[ARROW_X];
        let x = old + s[ARROW_D] * c[BOLT_SPEED];
        s[ARROW_X] = x;
        s[ARROW_T] -= 1;
        let pad = c[BOLT_RADIUS] + c[PLAYER_HALF];
        let y = s[ARROW_Y] - s[Y];
        if x.min(old) <= s[X] + pad
            && x.max(old) >= s[X] - pad
            && y >= -c[BOLT_RADIUS]
            && y <= c[PLAYER_H] + c[BOLT_RADIUS]
        {
            incoming(s, c, s[ARROW_D], c[BOLT_DAMAGE], 2);
            s[ARROW_T] = 0;
        }
    }
}
