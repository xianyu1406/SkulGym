//! Independent integer sweep for the room diagnostics.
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
/// Caller owns disjoint contiguous arrays of n states, n previous states,
/// n * cap rectangles and n triples of i32 respectively.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn sweep(
    n: usize,
    s: *mut arena::State,
    old: *const arena::State,
    rect: *const [i32; 4],
    cap: usize,
    h: i32,
    body: i32,
    events: *mut [i32; 3],
) {
    let (states, prev, boxes, out) = unsafe {
        (
            from_raw_parts_mut(s, n),
            from_raw_parts(old, n),
            from_raw_parts(rect, n * cap),
            from_raw_parts_mut(events, n),
        )
    };
    for (i, v) in states.iter_mut().enumerate() {
        out[i] = [0; 3];
        let row = &boxes[i * cap..(i + 1) * cap];
        let (px, py) = (prev[i][X], prev[i][Y]);
        for &[l, r, under, top] in row {
            if l >= r || under >= top || py >= top || py + body <= under {
                continue;
            }
            let hit = if px + h <= l && v[X] + h > l {
                -1
            } else if px - h >= r && v[X] - h < r {
                1
            } else {
                0
            };
            if hit != 0 {
                v[X] = if hit < 0 { l - h } else { r + h };
                v[X_REM] = 0;
                v[VX] = 0;
                out[i][0] = hit;
            }
        }
        for &[l, r, under, top] in row {
            if l >= r || under >= top || v[X] + h <= l || v[X] - h >= r {
                continue;
            }
            if py >= top && v[Y] <= top {
                v[Y] = top;
                v[GROUND] = 1;
                v[JUMPS] = 2;
                out[i][1] = top;
            } else if py + body <= under && v[Y] + body > under {
                v[Y] = under - body;
                out[i][2] = under;
            } else {
                continue;
            }
            v[VY] = 0;
            v[VY_REM] = 0;
            v[Y_REM] = 0;
        }
    }
}
