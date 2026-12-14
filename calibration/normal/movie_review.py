"""Pair the actual game presentations to the self-play input/response stream.
This tool never re-simulates actions or synthesizes missing pictures.
"""

from basech import *
from cinema import encoder, track
import subprocess, collections, hashlib, csv
import numpy as np


def decoded(path):
    args = [
        str(encoder()),
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "3",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-fps_mode",
        "passthrough",
        "-filter_threads",
        "1",
        "-vf",
        "scale=64:36:flags=area",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    with subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as p:
        while b := p.stdout.read(64 * 36):
            if len(b) != 64 * 36:
                raise ValueError("truncated frame")
            yield b
        err = p.stderr.read()
        if p.wait():
            raise RuntimeError(err.decode(errors="replace")[:512])


def inspect(name, i, tag):
    v = runs(name)[i]
    pre = read(lockfile(name))
    raw = batch(name) / v["file"]
    assert sha(raw) == v["sha256"]
    p = LOG / "movies" / name
    info = track(name, i, v["frames"])
    assert info == v["recording"] and pre["movie"]["source"] == "isolated_backbuffer"
    f = p / f"{i:04d}.mp4"
    idx = p / f"{i:04d}.frames.csv"
    rows = csvread(idx)
    periods = collections.Counter()
    bad = []
    frames = 0
    start = None

    def issue(q):
        if len(bad) < 30:
            bad.append(q)

    # Frame j applies the input accepted by the engine on the update
    # stamped in observation j-1; the reply arrives on the next update.
    for r in stream(raw):
        if r["kind"] == "spawn":
            start = r["state"]["unityFrame"]
            last = r["state"]
            continue
        if r["kind"] != "frame":
            continue
        s = r["state"]
        frames += 1
        if frames > len(rows):
            issue(["missing", frames])
            continue
        cue = rows[frames - 1]
        if not (
            int(cue["episode"]) == s["frame"] == frames
            and int(cue["input_unity"])
            == int(cue["present_unity"])
            == last["unityFrame"]
            == s["unityFrame"] - 1
        ):
            issue(["stamp", frames, cue["input_unity"], last["unityFrame"], s["unityFrame"]])
        if s["room"] and not s["blocked"] and not s["dialogue"]:
            periods[s["room"]] += 1
        last = s
    if frames != len(rows) or frames != v["frames"]:
        issue("receipt count")
    n = 0
    previous = b""
    constant = 0
    longest = 0
    top = 0
    dark = 0
    varying = 0
    h = hashlib.sha256()
    clip_stats = collections.defaultdict(collections.Counter)
    rooms = v["regions"]
    j = 0
    probe = hashlib.sha256()
    for pixels in decoded(f):
        n += 1
        while j + 1 < len(rooms) and rooms[j + 1]["start"] <= n:
            j += 1
        where = rooms[j]["room"]
        h.update(pixels)
        mono = np.frombuffer(pixels, dtype=np.uint8)
        peak = int(mono.max())
        span = peak - int(mono.min())
        top = max(top, peak)
        constant = constant + 1 if pixels == previous else 0
        longest = max(longest, constant)
        previous = pixels
        key = "dark" if peak < 12 else "uniform" if span < 8 else "visible"
        per = clip_stats[where]
        per[key] += 1
        if key == "visible":
            varying += 1
        if key == "dark":
            dark += 1
        if n % 60 == 0:
            probe.update(pixels)
    if n != frames:
        issue(["decode count", n, frames])
    if varying < 0.40 * max(1, n):
        issue("low contrast")
    for k, count in periods.items():
        if count > 90 and clip_stats[k]["visible"] < 0.5 * count:
            issue(["low contrast room", k])
    if info["state"] != "paired":
        issue("unpaired")
    report = dict(
        batch=name,
        i=i,
        status=v["status"],
        frame_log=info,
        ledger=v["sha256"],
        capture=pre["movie"],
        decoded=n,
        first_update=start,
        highest=top,
        dark=dark,
        contrast=varying,
        longest_static=longest,
        gray_decoded_hash=h.hexdigest(),
        sample_hash=probe.hexdigest(),
        rooms=clip_stats,
        flags=bad,
        checker=sha(Path(__file__)),
    )
    output = LOG / "movies" / name / (f"{i:04d}-" + tag + ".json")
    seal(output, report)
    print(
        name,
        i,
        info["state"],
        "ledger",
        frames,
        "decoded",
        n,
        "dark",
        dark,
        "nonuniform",
        varying,
        "longest equal",
        longest,
        "flags",
        bad[:3],
    )
    if bad:
        raise RuntimeError("video requires review")


def still(f, frame, p):
    assert frame >= 1 and not p.exists()
    args = [
        str(encoder()),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-n",
        "-ss",
        str((frame - 1) / 60),
        "-i",
        str(f),
        "-frames:v",
        "1",
        "-f",
        "image2",
        str(p),
    ]
    subprocess.run(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)


def excerpt(src, first, end, dst):
    assert first >= 1 and end >= first and not dst.exists()
    # Seek to a preceding whole second (60-frame GOP) and copy packets only.
    floor = max(0, (first - 1) // 60)
    args = [
        str(encoder()),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-n",
        "-ss",
        str(floor),
        "-i",
        str(src),
        "-t",
        str(end / 60 - floor),
        "-map",
        "0:v:0",
        "-c:v",
        "copy",
        "-an",
        "-movflags",
        "+faststart",
        str(dst),
    ]
    subprocess.run(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
    return floor * 60 + 1


if __name__ == "__main__":
    args = sys.argv[1:]
    inspect(args[0], int(args[1]), args[2] if len(args) > 2 else "validation")
