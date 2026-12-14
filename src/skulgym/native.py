"""Optional Rust/Rayon backend. ctypes.CDLL releases the GIL during advance()."""

import ctypes as ct
import sys
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "native"
LIB = (
    ROOT
    / "target"
    / "release"
    / ("skulgym_cpu.dll" if sys.platform == "win32" else "libskulgym_cpu.so")
)


class RustRunner:
    torch_stream = None

    def __init__(self, buffers, n, threads, repeat):
        if not LIB.exists():
            raise FileNotFoundError("Run cargo build --release --manifest-path native/Cargo.toml")
        if type(threads) is not int or not 1 <= threads <= 256:
            raise ValueError("expected threads from 1 to 256")
        lib = ct.CDLL(str(LIB))
        lib.layout_id.restype = ct.c_uint64
        expected = 0
        for byte in (ROOT / "src/layout.rs").read_bytes().replace(b"\r", b""):
            expected = (expected * 131 + byte) & 0xFFFFFFFFFFFFFFFF
        if lib.layout_id() != expected:
            raise RuntimeError("stale Rust ABI, rebuild native/")
        lib.create_pool.argtypes = [ct.c_size_t]
        lib.create_pool.restype = ct.c_void_p
        lib.destroy_pool.argtypes = [ct.c_void_p]
        lib.destroy_pool.restype = None
        self.call = lib.advance
        self.call.argtypes = [ct.c_void_p, ct.c_size_t] + [ct.c_void_p] * 8 + [ct.c_int32] * 3
        self.call.restype = None
        pool = lib.create_pool(threads)
        if not pool:
            raise RuntimeError("Rayon failed to create pool")
        weakref.finalize(self, lib.destroy_pool, pool)
        self.buffers = buffers
        if not all(t.is_contiguous() and t.device.type == "cpu" for t in buffers):
            raise ValueError("Rust requires contiguous CPU tensors")
        self.args = (pool, n, *(t.data_ptr() for t in buffers))
        self.repeat = repeat

    def run(self, op, seed=-1):
        self.call(*self.args, op, seed, self.repeat)
