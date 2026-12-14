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

type Params = [i32; 25];
fn tick(s: &mut State, w: &mut [i32], c: &Config, p: &Params, key: i64, f: &mut [i32]) {
    let cap = (w.len() - 8) / 28;
    let (globals, rows) = w.split_at_mut(8);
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
            globals[1] = if held == s[LOCK_DIR] { held } else { 0 };
        }
        s[ROOT_MOVE] = 0;
        let j = s[AGE] - 1;
        if (1..=5).contains(&j) {
            s[X] += globals[1] * ((7000 * j + 30) / 60 - (7000 * (j - 1) + 30) / 60);
        }
    }

    if s[E_BEGIN] == 7 {
        globals[2] = if globals[0] > 0 { 2 } else { 1 };
        globals[0] = if globals[2] == 2 { 0 } else { 24 };
    } else if globals[0] > 0 {
        globals[0] -= 1;
    }
    if globals[0] == 0 && s[DCD] == 0 {
        globals[2] = 0;
    }

    s[X] = s[X].clamp(globals[3], globals[4]);
    let (cast, face) = (s[E_CAST], s[LOCK_DIR]);

    for a in rows.chunks_exact_mut(28) {
        let dx = a[8] - s[X];
        let live = a[10] != 0 && a[9] > 0;
        a[15] = if live && cast > 0 {
            let b = A_TICKS + 7 * (cast as usize - 1);
            i32::from(
                dx * face <= c[b + 5] + a[17]
                    && dx * face >= -c[b + 2] - a[17]
                    && s[Y] <= c[BOSS_H] + c[b + 3],
            )
        } else {
            0
        };
        a[14] = i32::from(live && (dx.abs() <= p[2] || a[15] != 0));
    }
    for j in 0..cap {
        let o = j * 28;
        if rows[o + 10] != 0 && rows[o + 9] > 0 && rows[o] == 0 {
            let direct = rows[o + 14] != 0;
            let alert = rows
                .chunks_exact(28)
                .any(|a| a[14] != 0 && (rows[o + 8] - a[8]).abs() <= p[3]);
            if direct || alert {
                rows[o] = 1;
                rows[o + 1] = if direct { p[4] } else { 1 };
            }
        }
    }
    for (j, a) in rows.chunks_exact_mut(28).enumerate() {
        let old = a[8];
        let mut dealt = 0;
        let mut struck = 0;
        let mut contact = 0;
        let mut evaded = 0;
        let mut harm = 0;
        let mut interrupt = 0;
        if a[9] > 0 && a[10] != 0 {
            if a[3] == 1 {
                a[4] = if x0 >= a[8] { 1 } else { -1 };
            }
            if a[2] == a[19] {
                struck = 1;
                let dist = (x0 + p[12] - a[8]) * a[4];
                if a[16] == 3 {
                    a[23] = a[8] + a[4] * 1050;
                    a[24] = a[4] * 283;
                    a[25] = 55;
                } else if dist >= -c[ENEMY_BACK] - c[PLAYER_HALF] - 20
                    && dist <= c[ENEMY_REACH] + c[PLAYER_HALF] + 20
                    && y0 <= c[ENEMY_HEIGHT] + 20
                {
                    contact = 1;
                    if safe {
                        evaded = 1;
                    } else {
                        harm = a[21].min(s[HP]);
                        s[HP] -= harm;
                        s[PUSH_T] = 1;
                        s[PUSH_D] = a[4];
                    }
                }
            }
            if a[15] != 0 {
                interrupt = i32::from(a[2] > 0 && a[2] < a[19]);
                a[0] = 1;
                a[1] = 0;
                a[2] = 0;
                a[3] = p[5];
                a[5] = face * if cast == 2 { p[11] } else { p[10] };
                let base = if cast == 2 { c[B_DAMAGE] } else { c[A_DAMAGE] };
                let r = (s[RNG] % 100000) * 16807 % 1073741823;
                s[RNG] = r + 1;
                dealt = a[9].min(base + (r % 3 - 1) * p[15]);
                a[9] -= dealt;
            } else if a[0] > 0 {
                if a[3] > 0 {
                    let age = p[5] - a[3] + 1;
                    a[3] -= 1;
                    if a[3] == 0 && (s[X] + globals[6] - a[8]).abs() <= a[18] {
                        a[1] = 2;
                    }
                    if (2..=10).contains(&age) {
                        a[8] += (a[5].abs() * p[14 + age as usize] + 500) / 1000 * a[5].signum();
                    }
                }
                if a[3] == 0 {
                    if a[1] > 0 {
                        a[1] -= 1;
                    } else if a[2] > 0 {
                        a[2] += 1;
                        if a[16] != 3 && (a[19] - 4..=a[19]).contains(&a[2]) {
                            a[8] += a[22] * a[4];
                        }
                        if a[2] > a[20] {
                            a[2] = 0;
                        }
                    } else {
                        let dx = s[X] - a[8];
                        a[4] = if dx >= 0 { 1 } else { -1 };
                        if (dx + globals[6]).abs() <= a[18] {
                            a[2] = 1;
                            a[6] += 1;
                        } else {
                            a[8] += a[4] * a[7];
                        }
                    }
                }
            }
        }
        if a[10] != 0 {
            a[8] = a[8].clamp(globals[3], globals[4]);
        }
        if a[25] > 0 {
            a[23] += a[24];
            a[25] -= 1;
            if (x0 - 67 - a[23]).abs() <= 490 && y0 < 960 {
                contact = 1;
                evaded = i32::from(safe);
                harm = if safe { 0 } else { s[HP].min(a[21]) };
                s[HP] -= harm;
                a[25] = 0;
            }
        }
        a[13] = a[8] - old;
        let u = 17 + 12 * j;
        f[u + 11] = i32::from(dealt > 0 && a[9] == 0);
        f[u..u + 11].copy_from_slice(&[
            a[8], a[9], a[2], a[4], dealt, struck, contact, evaded, harm, interrupt, a[6],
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
/// Caller owns disjoint contiguous tensors, each with n complete rows.
/// One state, 8 globals + cap*28 actor words, repeat * (17 + 12*cap)
/// output words per row. Config, commands and budgets are read only.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn step(
    n: usize,
    s: *mut State,
    w: *mut i32,
    c: *const Config,
    p: *const Params,
    a: *const i64,
    slots: *mut i32,
    budget: *const i32,
    trace: *mut i32,
    repeat: usize,
    cap: usize,
) {
    let stride = 8 + 28 * cap;
    let width = 17 + 12 * cap;
    let (ss, ws, c, p, actions, ids, bs, logs) = unsafe {
        (
            from_raw_parts_mut(s, n),
            from_raw_parts_mut(w, n * stride),
            &*c,
            &*p,
            from_raw_parts(a, n),
            from_raw_parts_mut(slots, n),
            from_raw_parts(budget, n),
            from_raw_parts_mut(trace, n * repeat * width),
        )
    };
    let one = |(i, (((s, w), slot), frame)): (
        usize,
        (((&mut State, &mut [i32]), &mut i32), &mut [i32]),
    )| {
        for (j, f) in frame.chunks_exact_mut(width).enumerate() {
            f.fill(0);
            if (j as i32) < bs[i] && *slot >= 0 && s[HP] > 0 {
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
                if f[6] == 7 && (f[1] == 7 || f[1] == 8) {
                    s[INTENT] = if f[1] == 8 { 1 } else { -1 };
                }
                f[11] = *slot;
                let mut best = 1000000;
                let mut near = -1;
                for (k, v) in w[8..].chunks_exact(28).enumerate() {
                    if v[11] > 0 && v[9] > 0 {
                        f[13] += 1;
                        let delta = (v[8] - s[X]).abs() + 100000 * (1 - v[12]);
                        if delta < best {
                            best = delta;
                            near = k as i32;
                        }
                    }
                }
                if w[8 + *slot as usize * 28 + 9] <= 0 {
                    *slot = near;
                }
                f[12] = *slot;
                f[14] = s[DCD];
                f[15] = w[0];
                f[16] = w[2];
            }
        }
    };
    if n < 512 {
        ss.iter_mut()
            .zip(ws.chunks_exact_mut(stride))
            .zip(ids)
            .zip(logs.chunks_exact_mut(repeat * width))
            .enumerate()
            .for_each(one);
    } else {
        ss.par_iter_mut()
            .zip(ws.par_chunks_exact_mut(stride))
            .zip(ids)
            .zip(logs.par_chunks_exact_mut(repeat * width))
            .enumerate()
            .for_each(one);
    }
}
