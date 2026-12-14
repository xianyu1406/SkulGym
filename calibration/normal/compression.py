"""Compare local NVENC settings on a closed real-game video, never on training frames.
Sources are themselves encoded, so PSNR/SSIM estimate additional degradation only.
"""

from basech import *
from cinema import encoder
import re, subprocess, time

MODES = {
    "avc1": ["h264_nvenc", "1500k", "1780k", "2900k"],
    "avc2": ["h264_nvenc", "925k", "1180k", "2100k"],
    "av01": ["av1_nvenc", "845k", "1120k", "1900k"],
    "av02": ["av1_nvenc", "1180k", "1430k", "2300k"],
}


def test(tag, n, i):
    run = runs(n)[i]
    src = LOG / "movies" / n / f"{i:04d}.mp4"
    assert run["recording"]["sha256"] == sha(src)
    base = LOG / "encoding" / tag
    base.mkdir(parents=True, exist_ok=False)
    seal(
        base / "protocol.json",
        dict(
            source=sha(src),
            attempt=[n, i],
            options=MODES,
            notes="trial encodes from an already compressed calibration video. Equal interval, same clock and resolution.",
            tool=sha(Path(__file__)),
        ),
    )
    rows = []

    def execute(args):
        return subprocess.run(
            [str(encoder()), "-hide_banner", "-nostats", "-nostdin", "-n", *args],
            capture_output=True,
            timeout=180,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    for label, (enc, rate, limit, buf) in MODES.items():
        dst = base / (label + ".mp4")
        t = time.perf_counter()
        r = execute(
            [
                "-threads",
                "2",
                "-i",
                str(src),
                "-frames:v",
                "1310",
                "-an",
                "-pix_fmt",
                "yuv420p",
                "-c:v",
                enc,
                "-preset",
                "p5",
                "-rc",
                "vbr",
                "-b:v",
                rate,
                "-maxrate",
                limit,
                "-bufsize",
                buf,
                "-spatial-aq",
                "1",
                "-g",
                "120",
                "-bf",
                "0",
                "-movflags",
                "+frag_keyframe+empty_moov+default_base_moof",
                str(dst),
            ]
        )
        elapsed = time.perf_counter() - t
        log = r.stderr.decode(errors="replace")
        (base / (label + "-encode.txt")).write_text(log, encoding="utf8")
        row = dict(
            name=label,
            seconds=elapsed,
            returncode=r.returncode,
            bytes=None,
            ssim=None,
            psnr=None,
            hash=None,
        )
        if r.returncode == 0:
            s = execute(
                [
                    "-threads",
                    "1",
                    "-i",
                    str(dst),
                    "-threads",
                    "2",
                    "-i",
                    str(src),
                    "-filter_complex_threads",
                    "2",
                    "-filter_complex",
                    "[0:v]split=2[a][b];[1:v]split=2[c][d];[a][c]ssim=shortest=1[v];[b][d]psnr=shortest=1[w]",
                    "-map",
                    "[v]",
                    "-map",
                    "[w]",
                    "-f",
                    "null",
                    "-",
                ]
            )
            metrics = s.stderr.decode(errors="replace")
            (base / (label + "-quality.txt")).write_text(metrics, encoding="utf8")
            match = re.search(r"All:([0-9.]+)", metrics)
            peak = re.search(r"average:([0-9.]+)", metrics)
            row.update(
                bytes=dst.stat().st_size,
                ssim=float(match.group(1)) if match else None,
                psnr=float(peak.group(1)) if peak else None,
                hash=sha(dst),
            )
        rows.append(row)
        print(typed(row), flush=True)
    csvout(base / "encoding.csv", rows)
    seal(base / "data.json", rows)


if __name__ == "__main__":
    test(sys.argv[1], sys.argv[2], int(sys.argv[3]))
