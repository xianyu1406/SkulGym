"""One rendered file per registered attempt. Never use desktop or microphone capture.
The game writes its own backbuffer in presentation order and records each paired tick.
"""

from basech import *
import os, subprocess

ENCODER = "3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec"


def encoder():
    for p in (WORK / "video-tools" / "imageio_ffmpeg" / "binaries").glob("ffmpeg*.exe"):
        if sha(p) == ENCODER:
            return p
    raise RuntimeError("Video encoder absent or changed. See the local video runbook.")


def sources():
    return [
        BASE / "camera/bin/SkulGym.dll",
        BASE / "camera/bin/MovieRead.cs",
        BASE / "camera/bin/ClockReadout.cs",
        BASE / "build-video.ps1",
    ]


def plan():
    exe = encoder()
    assert exe.is_file() and all(q.is_file() for q in sources())
    return dict(
        source="isolated_backbuffer",
        resolution=[960, 540],
        fps=60,
        encoder=ENCODER,
        plugin=sha(BASE / "camera/bin/SkulGym.dll"),
        signature=sha(BASE / "CameraStream.cs"),
        audio=False,
        recorded="one game presentation per real input, before next game update",
    )


def setup(name, first, registration):
    folder = LOG / "movies" / name
    folder.mkdir(parents=True, exist_ok=True)
    prog = encoder()
    assert sha(prog) == registration["encoder"]
    for j in (".mp4", ".frames.csv"):
        if (folder / (f"{first:04d}" + j)).exists():
            raise FileExistsError("Recording already exists")
    os.environ["SKULGYM_MOVIE"] = str(folder)
    os.environ["SKULGYM_ENCODER"] = str(prog)
    os.environ["SKULGYM_FIRST"] = str(first)
    return folder


def lower_game(pid):
    # Only lower the render window owned by this isolated child. Never
    # minimize or close a user's application, inject desktop input or capture it.
    import ctypes
    from ctypes import wintypes as w

    ui = ctypes.WinDLL("user32", use_last_error=True)
    cb = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    ui.EnumWindows.argtypes = (cb, w.LPARAM)
    ui.GetWindowThreadProcessId.argtypes = (w.HWND, ctypes.POINTER(w.DWORD))
    ui.GetClassNameW.argtypes = (w.HWND, w.LPWSTR, ctypes.c_int)
    ui.SetWindowPos.argtypes = (
        w.HWND,
        w.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        w.UINT,
    )
    out = []

    @cb
    def visit(hwnd, tag):
        owner = w.DWORD()
        ui.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            name = ctypes.create_unicode_buffer(120)
            ui.GetClassNameW(hwnd, name, len(name))
            if name.value == "UnityWndClass":
                ok = ui.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x13)
                out.append(dict(kind=name.value, bottom=bool(ok)))
        return True

    ui.EnumWindows(visit, 0)
    return out


def track(name, i, expected):
    p = LOG / "movies" / name
    f = p / f"{i:04d}.mp4"
    index = p / f"{i:04d}.frames.csv"
    if not index.exists() or not f.exists():
        return dict(state="absent", expected=expected)
    abc = csvread(index)
    ids = [int(v["input_unity"]) for v in abc]
    black = sum(int(v["peak"]) < 6 for v in abc)
    wrong = sum(
        int(v["episode"]) != j or v["input_unity"] != v["present_unity"]
        for j, v in enumerate(abc, 1)
    )
    lost = sum(b - a != 1 for a, b in zip(ids, ids[1:]))
    passed = len(abc) == expected and not wrong and not lost and black < 0.98 * len(abc)
    return dict(
        state="paired" if passed else "mismatch",
        file=f.relative_to(ROOT).as_posix(),
        sha256=sha(f),
        frame_log=sha(index),
        expected=expected,
        count=len(abc),
        gaps=lost,
        mismatch=wrong,
        black=black,
        first=ids[0] if ids else None,
        last=ids[-1] if ids else None,
        bytes=f.stat().st_size,
    )
