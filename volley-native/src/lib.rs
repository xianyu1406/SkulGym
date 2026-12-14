//! Single-frame CPU reference for the external ballistics step.
use std::slice::from_raw_parts_mut;

/// # Safety
/// All five mutable row arrays must be contiguous, correctly sized, disjoint
/// and exclusively owned by the calling engine through this call.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn pulse(
    n: usize,
    state: *mut i32,
    control: *mut i32,
    keepers: *mut i32,
    orbs: *mut i32,
    events: *mut i32,
    frames: *mut i32,
    old: *const i32,
    capacity: usize,
    width: usize,
) {
    for i in 0..n {
        let (s, c, k, p, e, f) = unsafe {
            (
                from_raw_parts_mut(state.add(i * 128), 128),
                from_raw_parts_mut(control.add(i * 8), 8),
                from_raw_parts_mut(keepers.add(i * 8), 8),
                from_raw_parts_mut(orbs.add(i * capacity * 8), capacity * 8),
                from_raw_parts_mut(events.add(i * (10 + capacity * 3)), 10 + capacity * 3),
                from_raw_parts_mut(frames.add(i * width), width),
            )
        };
        e.fill(0);
        if f[0] == 0 {
            continue;
        }
        let x = (s[64] - 67) * 100;
        let y = unsafe { *old.add(2 * i + 1) } * 100;
        let pre_x = (unsafe { *old.add(2 * i) } - 67) * 100;
        for (a, q) in k.chunks_exact_mut(4).enumerate() {
            if q[0] == 0 {
                continue;
            }
            if q[3] != 0 {
                q[3] += 1
            } else if (q[1] - x).abs() <= c[0] {
                q[3] = 1;
                e[7 + a] = 1;
            }
            if q[3] == c[1] + 1 {
                e[a] = 1;
                for (vx, vy) in [
                    (12990, 7500),
                    (0, 15000),
                    (-12990, 7500),
                    (-12990, -7500),
                    (0, -15000),
                    (12990, -7500),
                ] {
                    if let Some(o) = p.chunks_exact_mut(8).find(|r| r[0] == 0) {
                        c[4] += 1;
                        o.copy_from_slice(&[c[4], q[0], q[1], q[2] + 80000, vx, vy, 0, 1]);
                    } else {
                        e[2] += 1;
                        c[5] += 1;
                    }
                }
                q[3] = -c[2];
            }
        }
        for (b, o) in p.chunks_exact_mut(8).enumerate() {
            if o[0] == 0 {
                continue;
            }
            o[2] += o[4];
            o[3] += o[5];
            o[6] += 1;
            let dy = o[3] - y;
            let contact = (o[2] - pre_x).abs() <= 26757 + c[3] && dy >= -c[3] && dy <= 85392 + c[3];
            if contact {
                let safe = f[8] != 0;
                let harm = if safe { 0 } else { s[71].min(c[7]) };
                s[71] -= harm;
                f[4] = s[71];
                e[3] += 1;
                e[4] += i32::from(safe);
                e[5] += harm;
                e[10 + 3 * b..13 + 3 * b].copy_from_slice(&[o[0], o[1], harm]);
            }
            if contact || o[6] >= c[6] {
                o[0] = 0;
                e[6] += 1;
            } else {
                e[9] += 1;
            }
        }
    }
}
