"""V2 movement plus versioned sensed solids and one-way stand segments.
Coordinates in millimetres. Tile (left, right, top, kind), kind 1 one-way, 2 solid from the ground.
"""

import ctypes as ct
import sys, torch, warp as wp
from .. import kernels as K, battle as B, layout as L
from .core import ROOT, Engine

LIB = (
    ROOT
    / "course-native/target/release"
    / ("skul_course.dll" if sys.platform == "win32" else "libskul_course.so")
)


wp.set_module_options({'enable_backward':False})

@wp.kernel
def course(
    s: wp.array2d(dtype=int),
    c: wp.array(dtype=int),
    a: wp.array(dtype=wp.int64),
    tiles: wp.array3d(dtype=int),
    cap: int,
    events: wp.array2d(dtype=int),
):
    i = wp.tid()
    px = s[i, L.X]
    py = s[i, L.Y]
    h = c[L.PLAYER_HALF]
    for j in range(4):
        events[i, j] = 0
    for j in range(10):
        s[i, L.E_BEGIN + j] = 0
    key = int(a[i])
    if key == 96 and s[i, L.GROUND] != 0:
        for k in range(cap):
            if (
                tiles[i, k, 3] == 1
                and tiles[i, k, 2] == py
                and px + h >= tiles[i, k, 0]
                and px - h <= tiles[i, k, 1]
            ):
                s[i, L.TEMPORARY] = 9
                s[i, L.GROUND] = 0
                events[i, 3] = 1
    if key < 0 or key > 11:
        key = 0
    cmd = B.choose(s, i, c, key)
    d = K.begin(s, i, c, cmd)
    s[i, L.BUTTON] = cmd // 3
    K.tick(s, i, c, d)
    floor = int(0)
    for k in range(cap):
        left = tiles[i, k, 0]
        right = tiles[i, k, 1]
        top = tiles[i, k, 2]
        kind = tiles[i, k, 3]
        if kind != 0:
            if kind == 2 and py < top and s[i, L.Y] < top:
                if px + h <= left and s[i, L.X] + h > left:
                    s[i, L.X] = left - h
                    s[i, L.X_REM] = 0
                    s[i, L.VX] = 0
                    events[i, 0] = 1
                if px - h >= right and s[i, L.X] - h < right:
                    s[i, L.X] = right + h
                    s[i, L.X_REM] = 0
                    s[i, L.VX] = 0
                    events[i, 0] = 1
            if (
                (kind == 2 or s[i, L.TEMPORARY] == 0)
                and py >= top
                and s[i, L.Y] <= top
                and s[i, L.X] + h >= left
                and s[i, L.X] - h <= right
            ):
                floor = wp.max(floor, top)
    if floor > 0:
        s[i, L.Y] = floor
        s[i, L.Y_REM] = 0
        s[i, L.VY] = 0
        s[i, L.VY_REM] = 0
        s[i, L.GROUND] = 1
        s[i, L.JUMPS] = 2
        events[i, 1] = floor
    s[i, L.TEMPORARY] = wp.max(0, s[i, L.TEMPORARY] - 1)
    events[i, 2] = s[i, L.E_BEGIN]


class Course:
    def __init__(self, tiles, device="cuda", backend="warp"):
        self.tiles = torch.as_tensor(tiles, device=device, dtype=torch.int32).contiguous()
        n, cap, f = self.tiles.shape
        if n < 1 or cap < 1 or f != 4 or not 1 <= cap <= 128:
            raise ValueError("invalid geometry")
        self.b = Engine(n, device, repeat=1, capacity=1)
        self.s = self.b.s
        self.s[:, L.FACE] = self.s[:, L.INTENT] = 1
        self.events = torch.zeros(n, 4, device=device, dtype=torch.int32)
        self.args = (self.s, self.b.rule_buffer, self.b.command, self.tiles)
        if backend == "rust":
            if self.s.is_cuda:
                raise ValueError("host reference only")
            self.kernel = ct.CDLL(str(LIB)).advance
            self.kernel.restype = None
            self.kernel.argtypes = [ct.c_size_t] + [ct.c_void_p] * 4 + [ct.c_size_t, ct.c_void_p]
            self.payload = (n, *(q.data_ptr() for q in self.args), cap, self.events.data_ptr())
        elif backend == "warp":
            self.arrays = [
                wp.from_torch(q, requires_grad=False) for q in self.args + (self.events,)
            ]
            self.kernel = wp.launch(
                course,
                dim=n,
                inputs=[*self.arrays[:-1], cap, self.arrays[-1]],
                device=wp.device_from_torch(self.s.device),
                stream=self.b.wpstream,
                record_cmd=True,
            )
            self.payload = None
        else:
            raise ValueError(backend)

    def tick(self, codes):
        self.b.command.copy_(codes)
        if self.payload:
            self.kernel(*self.payload)
        else:
            self.kernel.launch(stream=self.b.wpstream)
        return self.events

    def save(self):
        return self.s.clone()

    def restore(self, state):
        self.s.copy_(state)
