//! V5: per-actor wake, knockback and interrupt logic. V3 is compiled unchanged
//! as the player movement/ground attack implementation only (combat=1).
#![allow(dead_code)]
#[path = "../../native/src/arena.rs"]
mod arena;
#[path = "../../native/src/battle.rs"]
mod battle;
#[path = "../../native/src/layout.rs"]
mod layout;
use arena::{Config, State};
use layout::*;
use rayon::prelude::*;
use std::slice::{from_raw_parts, from_raw_parts_mut};

type Aux = [i32; 20];
type Frame = [i32; 39];
type Params = [i32; 25];

fn tick(s: &mut State, w: &mut Aux, c: &Config, p: &Params, key: i64, f: &mut Frame) {
    s[E_BEGIN..E_BEGIN + 10].fill(0);
    let active = s[DASH] > 0;
    let (x0, y0) = (s[X], s[Y]);
    let cmd = battle::choose(s, c, key);
    let d = arena::begin(s, c, cmd);
    s[BUTTON] = (cmd / 3) as i32;
    if active && s[DASH] == 0 {
        s[SAFE] = 0;
    }
    let safe = s[SAFE] > 0;
    arena::tick(s, c, d);
    if s[MODE] == 2 {
        if s[E_BEGIN] == 2 {
            let held = i32::from(key % 3 == 2) - i32::from(key % 3 == 1);
            w[8] = if held == s[LOCK_DIR] { held } else { 0 };
        }
        s[ROOT_MOVE] = 0;
        let j = s[AGE] - 1;
        if (1..=5).contains(&j) {
            s[X] += w[8] * ((7000 * j + 30) / 60 - (7000 * (j - 1) + 30) / 60);
        }
    }

    if s[E_BEGIN] == 7 {
        w[18] = if w[9] > 0 { 2 } else { 1 };
        w[9] = if w[18] == 2 { 0 } else { 24 };
    } else if w[9] > 0 {
        w[9] -= 1;
    }
    if w[9] == 0 && s[DCD] == 0 {
        w[18] = 0;
    }

    s[X] = s[X].clamp(p[0], p[1]);
    let (cast, face) = (s[E_CAST], s[LOCK_DIR]);
    let mut hits = 0;
    let mut alarm = 0;
    for (j, (x, hp)) in [(BX, BHP), (X2, HP2)].into_iter().enumerate() {
        let dx = s[x] - s[X];
        if s[hp] <= 0 {
            continue;
        }
        if cast > 0 {
            let b = A_TICKS + 7 * (cast as usize - 1);
            if dx * face <= c[b + 5] + c[BOSS_HALF]
                && dx * face >= -c[b + 2] - c[BOSS_HALF]
                && s[Y] <= c[BOSS_H] + c[b + 3]
            {
                hits |= 1 << j;
            }
        }
        if dx.abs() <= p[2] || hits & (1 << j) != 0 {
            alarm |= 1 << j;
        }
    }
    for (j, (x, hp)) in [(BX, BHP), (X2, HP2)].into_iter().enumerate() {
        let a = &mut w[j * 10..j * 10 + 10];
        let mut dealt = 0;
        let mut struck = 0;
        let mut contact = 0;
        let mut evaded = 0;
        let mut harm = 0;
        let mut interrupt = 0;
        let direct = alarm & (1 << j) != 0;
        if a[0] == 0 && (direct || (alarm != 0 && (s[BX] - s[X2]).abs() <= p[3])) {
            a[0] = 1;
            a[1] = if direct { p[4] } else { 1 };
        }
        if s[hp] > 0 {
            if a[3] == 1 {
                a[4] = if x0 >= s[x] { 1 } else { -1 };
            }
            if a[2] == p[7] {
                struck = 1;
                let dist = (x0 + p[12] - s[x]) * a[4];
                if dist >= -c[ENEMY_BACK] - c[PLAYER_HALF] - 20
                    && dist <= c[ENEMY_REACH] + c[PLAYER_HALF] + 20
                    && y0 <= c[ENEMY_HEIGHT] + 20
                {
                    contact = 1;
                    if safe {
                        evaded = 1;
                    } else {
                        harm = c[SWIPE_DMG].min(s[HP]);
                        s[HP] -= harm;
                        s[PUSH_T] = 1;
                        s[PUSH_D] = a[4];
                    }
                }
            }
            if hits & (1 << j) != 0 {
                interrupt = i32::from(a[2] > 0 && a[2] < p[7]);
                a[0] = 1;
                a[1] = 0;
                a[2] = 0;
                a[3] = p[5];
                a[5] = face * if cast == 2 { p[11] } else { p[10] };
                let base = if cast == 2 { c[B_DAMAGE] } else { c[A_DAMAGE] };
                let r = (s[RNG] % 100000) * 16807 % 1073741823;
                s[RNG] = r + 1;
                dealt = s[hp].min(base + (r % 3 - 1) * p[15]);
                s[hp] -= dealt;
            } else if a[0] > 0 {
                if a[3] > 0 {
                    let age = p[5] - a[3] + 1;
                    a[3] -= 1;
                    if a[3] == 0 && (s[X] - s[x]).abs() <= p[6] {
                        a[1] = 2;
                    }
                    if (2..=10).contains(&age) {
                        s[x] += (a[5].abs() * p[14 + age as usize] + 500) / 1000 * a[5].signum();
                    }
                }
                if a[3] == 0 {
                    if a[1] > 0 {
                        a[1] -= 1;
                    } else if a[2] > 0 {
                        a[2] += 1;
                        if (p[7] - 4..=p[7]).contains(&a[2]) {
                            s[x] += 40 * a[4];
                        }
                        if a[2] > p[8] {
                            a[2] = 0;
                        }
                    } else {
                        let dx = s[X] - s[x];
                        a[4] = if dx >= 0 { 1 } else { -1 };
                        if dx.abs() <= p[6] {
                            a[2] = 1;
                            a[6] += 1;
                        } else {
                            s[x] += a[4] * a[7];
                        }
                    }
                }
            }
        }
        s[x] = s[x].clamp(p[0], p[1]);
        let u = 11 + 11 * j;
        f[u..u + 11].copy_from_slice(&[
            s[x], s[hp], a[2], a[4], dealt, struck, contact, evaded, harm, interrupt, a[6],
        ]);
    }
    f[..11].copy_from_slice(&[
        1,
        key as i32,
        s[X],
        s[Y],
        s[HP],
        s[FACE],
        s[E_BEGIN],
        s[E_CAST],
        i32::from(safe),
        s[MODE],
        s[SERIAL],
    ]);
}

/// # Safety
/// Buffers are contiguous CPU tensors of n rows with fixed widths and lifetime
/// through return. w and s are mutable, disjoint, and owned by the caller.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn step(
    n: usize,
    s: *mut State,
    w: *mut Aux,
    c: *const Config,
    p: *const Params,
    a: *const i64,
    slots: *mut i32,
    budget: *const i32,
    trace: *mut Frame,
    repeat: usize,
) {
    let (ss, ws, c, p, actions, ids, bs, logs) = unsafe {
        (
            from_raw_parts_mut(s, n),
            from_raw_parts_mut(w, n),
            &*c,
            &*p,
            from_raw_parts(a, n),
            from_raw_parts_mut(slots, n),
            from_raw_parts(budget, n),
            from_raw_parts_mut(trace, n * repeat),
        )
    };
    let one = |(i, (((s, w), slot), frame)): (
        usize,
        (((&mut State, &mut Aux), &mut i32), &mut [Frame]),
    )| {
        for (j, f) in frame.iter_mut().enumerate() {
            f.fill(0);
            if (j as i32) < bs[i] && (s[BHP] > 0 || s[HP2] > 0) && s[HP] > 0 {
                let a = actions[i];
                tick(
                    s,
                    w,
                    c,
                    p,
                    if j == 0 {
                        a
                    } else if (6..=8).contains(&a) {
                        0
                    } else {
                        a % 3
                    },
                    f,
                );
                f[33] = *slot;
                f[35] =
                    i32::from(s[BHP] == 0 && f[15] > 0) + 2 * i32::from(s[HP2] == 0 && f[26] > 0);
                if s[BHP] == 0 && s[HP2] > 0 {
                    *slot = 1;
                } else if s[HP2] == 0 && s[BHP] > 0 {
                    *slot = 0;
                }
                f[34] = *slot;
                f[36] = s[DCD];
                f[37] = w[9];
                f[38] = w[18];
            }
        }
    };
    if n < 512 {
        ss.iter_mut()
            .zip(ws)
            .zip(ids)
            .zip(logs.chunks_mut(repeat))
            .enumerate()
            .for_each(one);
    } else {
        ss.par_iter_mut()
            .zip(ws)
            .zip(ids)
            .zip(logs.par_chunks_mut(repeat))
            .enumerate()
            .for_each(one);
    }
}
