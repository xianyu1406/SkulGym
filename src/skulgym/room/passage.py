"""Optional suspended solids for the V5.4 one-way platform course. No level-specific geometry.

Coordinates are integer millimetres. Each obstacle is [left, right, underside, top].
Keep suspended rectangles disjoint from stand segments. Resolve horizontal sweep first.
Use a zero-width rectangle as the inactive mask.
"""

import sys
import ctypes as ct
import torch
import warp as wp
from .. import layout as L
from ..tactics.core import ROOT
from ..tactics.terrain import Course

LIB = (
    ROOT
    / "passage-native/target/release"
    / ("skul_passage.dll" if sys.platform == "win32" else "libskul_passage.so")
)
wp.set_module_options({"enable_backward": False})


@wp.kernel
def resolve(
    s: wp.array2d(dtype=int),
    old: wp.array2d(dtype=int),
    box: wp.array3d(dtype=int),
    count: int,
    hw: int,
    height: int,
    events: wp.array2d(dtype=int),
):
    i = wp.tid()
    x = old[i, L.X]
    y = old[i, L.Y]
    for j in range(3):
        events[i, j] = 0
    for j in range(count):
        left = box[i, j, 0]
        right = box[i, j, 1]
        floor = box[i, j, 2]
        top = box[i, j, 3]
        if right > left and top > floor and y < top and y + height > floor:
            if x + hw <= left and s[i, L.X] + hw > left:
                s[i, L.X] = left - hw
                s[i, L.VX] = 0
                s[i, L.X_REM] = 0
                events[i, 0] = -1
            if x - hw >= right and s[i, L.X] - hw < right:
                s[i, L.X] = right + hw
                s[i, L.VX] = 0
                s[i, L.X_REM] = 0
                events[i, 0] = 1
    for j in range(count):
        left = box[i, j, 0]
        right = box[i, j, 1]
        floor = box[i, j, 2]
        top = box[i, j, 3]
        if right > left and top > floor and s[i, L.X] + hw > left and s[i, L.X] - hw < right:
            if y >= top and s[i, L.Y] <= top:
                s[i, L.Y] = top
                s[i, L.GROUND] = 1
                s[i, L.JUMPS] = 2
                s[i, L.Y_REM] = 0
                s[i, L.VY] = 0
                s[i, L.VY_REM] = 0
                events[i, 1] = top
            if y + height <= floor and s[i, L.Y] + height > floor:
                s[i, L.Y] = floor - height
                s[i, L.VY] = 0
                s[i, L.Y_REM] = 0
                s[i, L.VY_REM] = 0
                events[i, 2] = floor


class Passage(Course):
    def __init__(self, tiles, boxes, device="cuda", backend="warp", height=854, half=268):
        super().__init__(tiles, device, backend)
        self.box = torch.as_tensor(boxes, dtype=torch.int32, device=device).contiguous()
        n, c, d = self.box.shape
        if n != len(self.s) or d != 4 or not 1 <= c <= 64 or half <= 0 or height <= 0:
            raise ValueError("suspended solids geometry")
        self.old = self.save()
        self.contact = torch.zeros(n, 3, device=device, dtype=torch.int32)
        if backend == "rust":
            self.rust = ct.CDLL(str(LIB)).sweep
            self.rust.argtypes = [
                ct.c_size_t,
                ct.c_void_p,
                ct.c_void_p,
                ct.c_void_p,
                ct.c_size_t,
                ct.c_int32,
                ct.c_int32,
                ct.c_void_p,
            ]
            self.rust.restype = None
            self.ptrs = (
                n,
                self.s.data_ptr(),
                self.old.data_ptr(),
                self.box.data_ptr(),
                c,
                half,
                height,
                self.contact.data_ptr(),
            )
        else:
            self.rust = None
            self.bufs = [
                wp.from_torch(a, requires_grad=False)
                for a in (self.s, self.old, self.box, self.contact)
            ]
            self.command = wp.launch(
                resolve,
                dim=n,
                inputs=[*self.bufs[:3], c, half, height, self.bufs[3]],
                device=wp.device_from_torch(self.s.device),
                stream=self.b.wpstream,
                record_cmd=True,
            )

    def tick(self, codes):
        self.old.copy_(self.s)
        super().tick(codes)
        if self.rust is not None:
            self.rust(*self.ptrs)
        else:
            self.command.launch(stream=self.b.wpstream)
        return self.contact
