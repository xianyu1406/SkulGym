//! Synchronous ctypes boundary. Only the conversion from PyTorch addresses to
//! disjoint slices and pool ownership cross the unsafe boundary.
mod arena;
mod battle;
mod layout;
use arena::*;
use layout::*;
use rayon::prelude::*;
use rayon::{ThreadPool, ThreadPoolBuilder};
use std::slice::{from_raw_parts, from_raw_parts_mut};

#[unsafe(no_mangle)]
pub extern "C" fn create_pool(n: usize) -> *mut ThreadPool {
    match ThreadPoolBuilder::new().num_threads(n).build() {
        Ok(p) => Box::into_raw(Box::new(p)),
        Err(_) => std::ptr::null_mut(),
    }
}

/// # Safety
/// Pass a live pointer from create_pool once, after the last advance call.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn destroy_pool(p: *mut ThreadPool) {
    unsafe { drop(Box::from_raw(p)) };
}

#[unsafe(no_mangle)]
pub extern "C" fn layout_id() -> u64 {
    include_bytes!("layout.rs")
        .iter()
        .filter(|&&v| v != 13)
        .fold(0_u64, |h, &v| h.wrapping_mul(131).wrapping_add(v as u64))
}

fn encode(s: &State, scale: &[f32; OBS], out: &mut [f32]) {
    for k in 0..OBS {
        out[k] = s[T + k] as f32 * scale[k];
    }
}

type Row<'a> = (
    &'a mut State,
    &'a mut [f32; FLOATS],
    &'a mut [u8; FLAGS],
    &'a mut [i32; METRICS],
);

/// # Safety
/// Pool and all input buffers live for the whole call. Matrices are contiguous
/// row-major CPU tensors with n rows. Outputs and mutable state do not alias.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn advance(
    pool: *const ThreadPool,
    n: usize,
    s: *mut State,
    c: *const Config,
    scale: *const [f32; OBS],
    actions: *const i64,
    out: *mut [f32; FLOATS],
    flags: *mut [u8; FLAGS],
    metrics: *mut [i32; METRICS],
    selected: *const u8,
    op: i32,
    seed: i32,
    repeat: i32,
) {
    let (pool, states, c, scale, actions, out, flags, metrics, selected) = unsafe {
        (
            &*pool,
            from_raw_parts_mut(s, n),
            &*c,
            &*scale,
            from_raw_parts(actions, n),
            from_raw_parts_mut(out, n),
            from_raw_parts_mut(flags, n),
            from_raw_parts_mut(metrics, n),
            from_raw_parts(selected, n),
        )
    };
    let step = |(i, (s, o, f, m)): (usize, Row)| {
        if f[TERMINATED] != 0 || f[TRUNCATED] != 0 {
            o[OBS..2 * OBS].fill(0.0);
        }
        f[TERMINATED..].fill(0);
        m.fill(0);
        let mut reward = 0;
        if op == 0 {
            let mut a = actions[i];
            let button = if c[MOTION_V2] != 0 && (3..9).contains(&a) {
                if a < 6 { 1 } else { 2 }
            } else {
                0
            };
            let mut d = 0;
            if c[COMBAT] != 0 {
                if !(0..BATTLE_ACTIONS as i64).contains(&a) {
                    a = 0;
                    f[REJECTED] = 1;
                }
                let need = battle::bits(a);
                if need & battle::available(s, c) != need {
                    f[REJECTED] = 1;
                }
                if f[REJECTED] != 0 {
                    reward -= c[COST_ILLEGAL];
                }
            } else {
                if !legal(s, c, a) {
                    a = if button > 0 && s[MOVE] == 0 { a % 3 } else { 0 };
                    f[REJECTED] = 1;
                    reward -= c[COST_ILLEGAL];
                }
                d = begin(s, c, a);
                s[BUTTON] = button;
            }
            let (hp, bhp) = (s[HP], s[BHP] + s[HP2]);
            for j in 0..repeat {
                if c[COMBAT] != 0 {
                    s[E_BEGIN..E_BEGIN + 10].fill(0);
                    let held = if battle::bits(a) & 2 != 0 { 0 } else { a % 3 };
                    let cmd = battle::choose(s, c, if j == 0 { a } else { held });
                    let walk = begin(s, c, cmd);
                    s[BUTTON] = (cmd / 3) as i32;
                    tick(s, c, walk);
                    for k in 0..10 {
                        if s[E_BEGIN + k] != 0 {
                            m[3 + k] = s[E_BEGIN + k];
                        }
                    }
                } else {
                    if j > 0 {
                        s[BUTTON] = 0;
                    }
                    tick(
                        s,
                        c,
                        if j > 0 && f[REJECTED] != 0 && button == 2 {
                            0
                        } else {
                            d
                        },
                    );
                }
                m[0] += 1;
                if (s[BHP] == 0 && s[HP2] == 0) || s[HP] == 0 || s[T] >= c[HORIZON] {
                    break;
                }
            }
            let won = s[BHP] == 0 && s[HP2] == 0;
            let terminal = won || s[HP] == 0;
            let timeout = !terminal && s[T] >= c[HORIZON];
            m[1] = bhp - s[BHP] - s[HP2];
            m[2] = hp - s[HP];
            reward += m[1] * c[REWARD_DEAL] - m[2] * c[COST_HIT];
            if terminal {
                reward += if won { c[BONUS_WIN] } else { -c[COST_LOSE] };
            }
            if terminal || timeout {
                f[WON] = won as u8;
                f[TERMINATED] = terminal as u8;
                f[TRUNCATED] = timeout as u8;
                encode(s, scale, &mut o[OBS..]);
                spawn(s, c, -1, i);
            }
        } else if op == 1 || (op == 2 && selected[i] != 0) {
            spawn(s, c, seed, i);
        }
        encode(s, scale, o);
        o[2 * OBS] = reward as f32 * 0.001;
        if c[COMBAT] != 0 {
            let avail = battle::available(s, c);
            for (a, bit) in f[..BATTLE_ACTIONS].iter_mut().enumerate() {
                let need = battle::bits(a as i64);
                *bit = u8::from(need & avail == need);
            }
        } else {
            for (a, bit) in f[..ACTIONS].iter_mut().enumerate() {
                *bit = legal(s, c, a as i64) as u8;
            }
        }
    };
    // Avoid a cross-thread wakeup for tiny batches and the single-core baseline.
    if n < 512 || pool.current_num_threads() == 1 {
        for i in 0..n {
            step((
                i,
                (&mut states[i], &mut out[i], &mut flags[i], &mut metrics[i]),
            ));
        }
    } else {
        pool.install(|| {
            (states, out, flags, metrics)
                .into_par_iter()
                .enumerate()
                .with_min_len(64)
                .for_each(step)
        });
    }
}
