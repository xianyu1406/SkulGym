//! Independent integer reference for the Warp state machine.
use crate::layout::*;

pub type State = [i32; STATE];
pub type Config = [i32; RULES];

fn mix(x: i32) -> i32 {
    let mut u = x as u32;
    for _ in 0..2 {
        u = (u ^ (u >> 16)).wrapping_mul(73244475);
    }
    ((u ^ (u >> 16)) & 0x7fff_ffff) as i32
}
fn draw(s: &mut State, n: i32) -> i32 {
    let x = s[RNG];
    s[RNG] = (x + 1) & 0x3fff_ffff;
    mix(x) % n
}
pub fn spawn(s: &mut State, c: &Config, seed: i32, i: usize) {
    if seed >= 0 {
        s[KEY] = mix(seed ^ mix(i as i32 + 1));
        s[EP] = 0;
        s[TOTAL] = 0;
    } else {
        s[EP] = (s[EP] + 1) & 0x3fff_ffff;
    }
    s[RNG] = mix(s[KEY] ^ mix(s[EP] + 1)) & 0x3fff_ffff;
    s[HELD..].fill(0);
    let a = c[SPAWN_JITTER];
    s[X] = c[SPAWN_X] + draw(s, 2 * a + 1) - a;
    s[BX] = c[BOSS_SPAWN_X] + draw(s, 2 * a + 1) - a;
    s[FACE] = if s[X] <= s[BX] { 1 } else { -1 };
    s[INTENT] = s[FACE];
    s[DIR] = -s[FACE];
    s[GROUND] = 1;
    s[JUMPS] = 2;
    s[HP] = c[PLAYER_HP];
    s[BHP] = c[BOSS_HP];
    s[X2] = c[TARGET2_X];
    s[HP2] = if c[COMBAT] > 1 && c[TARGETS] == 2 {
        c[BOSS_HP]
    } else {
        0
    };
    s[W1] = c[BOSS_HALF];
    s[H1] = c[BOSS_H];
    s[W2] = c[BOSS_HALF];
    s[H2] = c[BOSS_H];
    s[TIMER] = c[CHASE_TICKS] + draw(s, c[CHASE_JITTER] + 1);
}
pub fn legal(s: &State, c: &Config, a: i64) -> bool {
    if a == 0 {
        return true;
    }
    if s[MOVE] > 0 || (c[FLAT] != 0 && a >= 9) {
        return false;
    }
    if c[MOTION_V2] != 0 && a < 9 {
        return match a {
            1..=2 => true,
            3..=5 => s[JUMPS] > 0 && s[BUTTON] != 1,
            6..=8 => s[DCD] == 0 && s[BUTTON] != 2,
            _ => false,
        };
    }
    if s[DASH] > 0 {
        return false;
    }
    match a {
        1..=2 | 9..=11 => true,
        3..=5 => s[JUMPS] > 0,
        6..=8 => s[DCD] == 0,
        12..=14 => s[SCD] == 0,
        _ => false,
    }
}
pub fn begin(s: &mut State, c: &Config, a: i64) -> i32 {
    let d = [0, -1, 1][(a % 3) as usize];
    if c[MOTION_V2] != 0 {
        if a >= 3 {
            s[FACE] = s[INTENT];
        }
        if d != 0 && a < 6 && s[DASH] == 0 && s[TRAIL] == 0 {
            s[INTENT] = d;
        }
    }
    if d != 0 && (c[MOTION_V2] == 0 || !(3..9).contains(&a)) && s[DASH] == 0 && s[TRAIL] == 0 {
        s[FACE] = d;
    }
    match a {
        12..=14 => {
            s[MOVE] = 2;
            s[LEFT] = c[SKILL_WIND] + c[SKILL_LIVE] + c[SKILL_END];
            s[SCD] = c[SKILL_CD];
        }
        9..=11 => {
            s[MOVE] = 1;
            s[LEFT] = c[ATK_WIND] + c[ATK_LIVE] + c[ATK_END];
        }
        6..=8 => {
            s[DASH_FACE] = s[FACE];
            s[TRAIL] = 0;
            s[DASH] = c[DASH_TICKS];
            s[SAFE] = s[SAFE].max(c[DASH_SAFE]);
            s[DCD] = c[DASH_CD];
            if c[MOTION_V2] != 0 {
                if s[COMBO] > 0 {
                    s[COMBO] = 0;
                } else {
                    s[COMBO] = c[DASH_WINDOW] + 1;
                    s[DCD] = 0;
                }
            }
        }
        3..=5 => {
            if c[MOTION_V2] != 0 {
                s[VY_REM] = if s[GROUND] != 0 {
                    c[JUMP_SUB]
                } else {
                    c[AIR_JUMP_SUB]
                };
                s[TRAIL] = s[TRAIL].max(s[DASH]);
                s[DASH] = 0;
            }
            s[VY] = if s[GROUND] != 0 { c[JUMP] } else { c[AIR_JUMP] };
            s[JUMPS] -= 1;
            s[GROUND] = 0;
        }
        _ => {}
    }
    if a < 6 { d } else { 0 }
}

fn impulse(s: &mut State, c: &Config, d: i32) {
    let remaining = s[DASH].max(s[TRAIL]);
    let dx = if remaining > 0 {
        let k = (c[DASH_TICKS] - remaining) as usize;
        s[TRAIL] = (s[TRAIL] - 1).max(0);
        c[DASH_CURVE + k] * s[DASH_FACE]
    } else if d != 0 {
        s[INTENT] = d;
        if s[BUTTON] != 1 {
            s[FACE] = d;
        }
        d * (1000 * c[SPEED] + c[SPEED_SUB])
    } else {
        0
    };
    let mut vy =
        (s[VY] * 1000 + s[VY_REM] - 1000 * c[GRAVITY] - c[GRAVITY_SUB]).max(-1000 * c[FALL_LIMIT]);
    if s[DASH] > 0 {
        vy = 0;
    }
    let tx = 1000 * s[X] + s[X_REM] + dx;
    let ty = 1000 * s[Y] + s[Y_REM] + vy;
    let x = tx.clamp(1000 * c[PLAYER_HALF], 1000 * (c[WIDTH] - c[PLAYER_HALF]));
    let mut y = ty.clamp(0, 1000 * (c[HEIGHT] - c[PLAYER_H]));
    let xx = (x + 500) / 1000;
    let mut yy = (y + 500) / 1000;
    let mut floor = 0;
    if c[FLAT] == 0 {
        for b in [LEDGE1_LEFT, LEDGE2_LEFT] {
            let top = c[b + 2];
            if s[Y] >= top
                && yy <= top
                && xx + c[PLAYER_HALF] >= c[b]
                && xx - c[PLAYER_HALF] <= c[b + 1]
            {
                floor = floor.max(top);
            }
        }
    }
    if yy <= floor {
        yy = floor;
        y = 1000 * yy;
        vy = 0;
        s[GROUND] = 1;
        s[JUMPS] = 2;
    } else {
        s[GROUND] = 0;
        s[JUMPS] = s[JUMPS].min(1);
        if y != ty {
            vy = 0;
        }
    }
    s[VX] = xx - s[X];
    s[VY] = (vy.abs() + 500) / 1000 * vy.signum();
    s[X] = xx;
    s[Y] = yy;
    s[X_REM] = x - xx * 1000;
    s[Y_REM] = y - yy * 1000;
    s[VY_REM] = vy - s[VY] * 1000;
}

fn motion(s: &mut State, c: &Config, d: i32) {
    let h = c[PLAYER_HALF];
    let (mut vx, mut vy) = (s[VX], s[VY]);
    if s[DASH] > 0 {
        vx = s[FACE] * c[DASH_SPEED];
        vy = 0;
    } else {
        if d != 0 {
            vx = (vx + d * c[ACCEL]).clamp(-c[SPEED], c[SPEED]);
        } else {
            vx -= vx.clamp(-c[DRAG], c[DRAG]);
        }
        vy = (vy - c[GRAVITY]).max(-c[FALL_LIMIT]);
    }
    let x = (s[X] + vx).clamp(h, c[WIDTH] - h);
    if x != s[X] + vx {
        vx = 0;
    }
    let mut y = s[Y] + vy;
    let mut floor = 0;
    for b in [LEDGE1_LEFT, LEDGE2_LEFT] {
        let top = c[b + 2];
        if c[FLAT] == 0 && s[Y] >= top && y <= top && x + h >= c[b] && x - h <= c[b + 1] {
            floor = floor.max(top);
        }
    }
    if y <= floor {
        y = floor;
        vy = 0;
        s[GROUND] = 1;
        s[JUMPS] = 2;
    } else {
        s[GROUND] = 0;
        s[JUMPS] = s[JUMPS].min(1);
        if y >= c[HEIGHT] - c[PLAYER_H] {
            y = c[HEIGHT] - c[PLAYER_H];
            vy = vy.min(0);
        }
    }
    s[X] = x;
    s[Y] = y;
    s[VX] = vx;
    s[VY] = vy;
}
fn strike(s: &mut State, c: &Config) {
    if s[MOVE] == 0 {
        return;
    }
    let b = if s[MOVE] == 1 { ATK_WIND } else { SKILL_WIND };
    let end = c[b + 2];
    if s[LEFT] > end && s[LEFT] <= end + c[b + 1] && s[CONNECTED] == 0 {
        let dist = (s[BX] - s[X]) * s[FACE];
        if dist >= -c[BOSS_HALF]
            && dist <= c[b + 3] + c[BOSS_HALF]
            && 2 * s[Y] + c[PLAYER_H] <= 2 * c[BOSS_H] + c[b + 4]
        {
            s[BHP] = (s[BHP] - c[b + 5]).max(0);
            s[CONNECTED] = 1;
        }
    }
    s[LEFT] -= 1;
    if s[LEFT] == 0 {
        s[MOVE] = 0;
        s[CONNECTED] = 0;
    }
}
fn hurt(s: &mut State, c: &Config, dmg: i32) {
    s[HP] = (s[HP] - dmg).max(0);
    s[SAFE] = c[HURT_SAFE];
}
fn volley(s: &mut State, c: &Config) {
    let mut emitted = 0;
    for b in (SHOTS..STATE).step_by(STRIDE) {
        if s[b + 4] == 0 && emitted < c[SHOT_COUNT] {
            s[b] = s[BX];
            s[b + 1] = c[SHOT_Y];
            s[b + 2] = s[DIR] * c[SHOT_SPEED];
            s[b + 3] = c[SHOT_VY] + emitted * c[SHOT_SPREAD];
            s[b + 4] = c[SHOT_TTL];
            emitted += 1;
        }
    }
}
fn boss(s: &mut State, c: &Config) {
    let mut t = s[TIMER] - 1;
    s[BVX] = 0;
    match s[PHASE] {
        0 => {
            let delta = s[X] - s[BX];
            s[DIR] = if delta >= 0 { 1 } else { -1 };
            let speed = (delta.abs() - c[STAND_OFF]).clamp(0, c[BOSS_SPEED]);
            let bx = (s[BX] + s[DIR] * speed).clamp(c[BOSS_HALF], c[WIDTH] - c[BOSS_HALF]);
            s[BVX] = bx - s[BX];
            s[BX] = bx;
            if t == 0 {
                s[PHASE] = 1;
                let choices = if delta.abs() <= c[SWIPE_REACH] + c[PLAYER_HALF] {
                    3
                } else {
                    2
                };
                s[PATTERN] = 1 + draw(s, choices);
                s[TARGET] = s[X];
                s[HIT] = 0;
                t = match s[PATTERN] {
                    1 => c[VOLLEY_WIND],
                    2 => c[PILLAR_WIND],
                    _ => c[SWIPE_WIND],
                };
            }
        }
        1 if t == 0 => {
            s[PHASE] = 2;
            t = match s[PATTERN] {
                1 => c[VOLLEY_LIVE],
                2 => c[PILLAR_LIVE],
                _ => c[SWIPE_LIVE],
            };
        }
        2 => {
            if s[PATTERN] == 1 {
                if s[HIT] == 0 {
                    volley(s, c);
                    s[HIT] = 1;
                }
            } else if s[SAFE] == 0 && s[HIT] == 0 {
                let delta = (s[X] - s[BX]) * s[DIR];
                let h = c[PLAYER_HALF];
                if s[PATTERN] == 2 {
                    if (s[X] - s[TARGET]).abs() <= h + c[PILLAR_HALF] && s[Y] <= c[PILLAR_H] {
                        hurt(s, c, c[PILLAR_DMG]);
                        s[HIT] = 1;
                    }
                } else if delta >= -h && delta <= h + c[SWIPE_REACH] && s[Y] <= c[SWIPE_H] {
                    hurt(s, c, c[SWIPE_DMG]);
                    s[HIT] = 1;
                }
            }
            if t == 0 {
                s[PHASE] = 3;
                t = c[RECOVER_TICKS];
            }
        }
        3 if t == 0 => {
            s[PHASE] = 0;
            s[PATTERN] = 0;
            s[HIT] = 0;
            s[TARGET] = 0;
            t = c[CHASE_TICKS] + draw(s, c[CHASE_JITTER] + 1);
        }
        _ => {}
    }
    s[TIMER] = t;
}
fn swept(x: i32, y: i32, dx: i32, dy: i32, w: i32, bot: i32, top: i32) -> bool {
    if x.min(x + dx) > w || x.max(x + dx) < -w || y.min(y + dy) > top || y.max(y + dy) < bot {
        return false;
    }
    (2 * (x * dy - y * dx) + (bot + top) * dx).abs() <= 2 * w * dy.abs() + (top - bot) * dx.abs()
}
fn bullets(s: &mut State, c: &Config, x0: i32, y0: i32) {
    let r = c[SHOT_HALF];
    for b in (SHOTS..STATE).step_by(STRIDE) {
        if s[b + 4] == 0 {
            continue;
        }
        let (x, y, dx, dy) = (s[b], s[b + 1], s[b + 2], s[b + 3]);
        s[b + 4] -= 1;
        if s[SAFE] == 0
            && swept(
                x - x0,
                y - y0,
                dx - (s[X] - x0),
                dy - (s[Y] - y0),
                c[PLAYER_HALF] + r,
                -r,
                c[PLAYER_H] + r,
            )
        {
            hurt(s, c, c[SHOT_DMG]);
            s[b + 4] = 0;
        }
        if s[b + 4] == 0
            || x + dx < -r
            || x + dx > c[WIDTH] + r
            || y + dy < -r
            || y + dy > c[HEIGHT] + r
        {
            s[b..b + STRIDE].fill(0);
        } else {
            s[b] = x + dx;
            s[b + 1] = y + dy;
        }
    }
}
pub fn tick(s: &mut State, c: &Config, d: i32) {
    let (x0, y0) = (s[X], s[Y]);
    if c[MOTION_V2] != 0 {
        if c[COMBAT] != 0 && (s[MODE] == 4 || s[MODE] == 5) {
            s[VY] = 0;
            s[VY_REM] = 0;
            s[VX] = 0;
        } else {
            impulse(s, c, d);
        }
        if s[COMBO] > 0 {
            s[COMBO] -= 1;
            if s[COMBO] == 0 {
                s[DCD] = c[DASH_CD];
            }
        }
    } else {
        motion(s, c, d);
    }
    if c[COMBAT] != 0 {
        crate::battle::offense(s, c);
        crate::battle::threats(s, c);
    } else if c[FLAT] == 0 {
        strike(s, c);
    }
    if c[COMBAT] == 0 && c[FLAT] == 0 && s[BHP] > 0 {
        boss(s, c);
        bullets(s, c, x0, y0);
    }
    if s[DASH] == 1 {
        s[VX] = 0;
    }
    let last = if c[COMBAT] != 0 { DCD } else { SCD };
    for k in &mut s[DASH..=last] {
        *k = (*k - 1).max(0);
    }
    s[T] += 1;
    s[TOTAL] = (s[TOTAL] + 1) & 0x3fff_ffff;
}
