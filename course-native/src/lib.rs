//! Single actor motion on a sensed local cross-section. No game assets.
#![allow(dead_code)]
#[path = "../../native/src/arena.rs"]
mod arena;
#[path = "../../native/src/battle.rs"]
mod battle;
#[path = "../../native/src/layout.rs"]
mod layout;
use layout::*;
use std::slice::{from_raw_parts, from_raw_parts_mut};
/// # Safety
/// Every pointer must refer to a nonoverlapping contiguous CPU array of
/// the documented dimensions, with ownership held through this call.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn advance(
    n: usize,
    s: *mut arena::State,
    c: *const arena::Config,
    a: *const i64,
    tiles: *const i32,
    cap: usize,
    events: *mut i32,
) {
    let (states, c, commands, objects, info) = unsafe {
        (
            from_raw_parts_mut(s, n),
            &*c,
            from_raw_parts(a, n),
            from_raw_parts(tiles, n * cap * 4),
            from_raw_parts_mut(events, n * 4),
        )
    };
    for (i, v) in states.iter_mut().enumerate() {
        let out = &mut info[i * 4..i * 4 + 4];
        out.fill(0);
        let row = &objects[i * cap * 4..(i + 1) * cap * 4];
        v[E_BEGIN..E_BEGIN + 10].fill(0);
        let (px, py) = (v[X], v[Y]);
        let a = commands[i];
        if a == 96
            && v[GROUND] != 0
            && row.chunks_exact(4).any(|q| {
                q[3] == 1
                    && q[2] == py
                    && px + c[PLAYER_HALF] >= q[0]
                    && px - c[PLAYER_HALF] <= q[1]
            })
        {
            v[TEMPORARY] = 9;
            v[GROUND] = 0;
            out[3] = 1;
        }
        let key = if (0..=11).contains(&a) { a } else { 0 };
        let cmd = battle::choose(v, c, key);
        let d = arena::begin(v, c, cmd);
        v[BUTTON] = (cmd / 3) as i32;
        arena::tick(v, c, d);
        let h = c[PLAYER_HALF];
        let mut floor = 0;
        for q in row.chunks_exact(4) {
            if q[3] == 0 {
                continue;
            }
            if q[3] == 2 && py < q[2] && v[Y] < q[2] {
                if px + h <= q[0] && v[X] + h > q[0] {
                    v[X] = q[0] - h;
                    v[X_REM] = 0;
                    v[VX] = 0;
                    out[0] = 1;
                }
                if px - h >= q[1] && v[X] - h < q[1] {
                    v[X] = q[1] + h;
                    v[X_REM] = 0;
                    v[VX] = 0;
                    out[0] = 1;
                }
            }
            if (q[3] == 2 || v[TEMPORARY] == 0)
                && py >= q[2]
                && v[Y] <= q[2]
                && v[X] + h >= q[0]
                && v[X] - h <= q[1]
            {
                floor = floor.max(q[2]);
            }
        }
        if floor > 0 {
            v[Y] = floor;
            v[Y_REM] = 0;
            v[VY] = 0;
            v[VY_REM] = 0;
            v[GROUND] = 1;
            v[JUMPS] = 2;
            out[1] = floor;
        }
        v[TEMPORARY] = (v[TEMPORARY] - 1).max(0);
        out[2] = v[E_BEGIN];
    }
}
