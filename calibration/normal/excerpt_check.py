"""Make a contiguous, stream-copy excerpt of the real client video.
Verify every compressed display packet (SHA256), in order, against its source.
These excerpts end after the visible boss chest, not at the earlier counter.
"""

from basech import *
from cinema import encoder
from movie_review import excerpt
import subprocess


def frames(p, length):
    result = subprocess.run(
        [
            str(encoder()),
            "-nostdin",
            "-loglevel",
            "error",
            "-hide_banner",
            "-i",
            str(p),
            "-map",
            "0:v:0",
            "-c:v",
            "copy",
            "-frames:v",
            str(length),
            "-f",
            "framehash",
            "-hash",
            "sha256",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=True,
    )
    return [v.split(b",")[-1].strip() for v in result.stdout.splitlines() if v[:1] == b"0"]


def export(n, i, parts):
    folder = LOG / "movies" / n
    movie = folder / f"{i:04d}.mp4"
    hi = max(v[2] for v in parts)
    index = csvread(folder / f"{i:04d}.frames.csv")
    assert len(index) >= hi
    initial = int(index[0]["input_unity"])
    for tick, row in enumerate(index[:hi]):
        assert (
            int(row["episode"]) == tick + 1
            and int(row["present_unity"]) == int(row["input_unity"]) == initial + tick
        )
    hashes = frames(movie, hi)
    assert len(hashes) == hi
    for what, start, stop in parts:
        dst = folder / f"{i:04d}-{what}.mp4"
        assert (start - 1) % 60 == 0
        if not dst.is_file():
            assert excerpt(movie, start, stop, dst) == start
        packet = frames(dst, stop - start + 4)
        assert len(packet) == stop - start + 1, (len(packet), start, stop)
        assert packet == hashes[start - 1 : stop], (packet[0], hashes[start - 1])
        item = dict(
            filename=dst.name,
            origin=movie.name,
            sha256=sha(dst),
            source_start=start,
            source_end=stop,
            frames=len(packet),
            seconds=len(packet) / 60,
            bytes=dst.stat().st_size,
            verified_compressed_frames=len(hashes[start - 1 : stop]),
            coded_packets=hashlib.sha256(b"".join(packet)).hexdigest(),
            script=sha(Path(__file__)),
        )
        rec = dst.with_suffix(".json")
        if rec.exists():
            assert read(rec)["sha256"] == item["sha256"]
        else:
            seal(rec, item)
        print(what, item["frames"], item["seconds"], "verified", item["sha256"], flush=True)


if __name__ == "__main__":
    export(
        sys.argv[1],
        int(sys.argv[2]),
        [(k, int(lo), int(hi)) for k, lo, hi in (p.split("/") for p in sys.argv[3:])],
    )
