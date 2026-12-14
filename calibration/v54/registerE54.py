from common54 import *
from freeze54 import freeze
from screen54 import task


def design():
    use = [
        (448377, 8, 3),
        (336722, 15, 3),
        (471710, 12, 6),
        (448377, 22, 4),
        (336722, 25, 6),
        (448377, 30, 7),
        (336722, 7, 2),
    ]
    return [
        task(z, "E" + str(j), [0] * rest + [2] * n, "clear", "E", "all_three", "room", 3800)
        for j, (z, n, rest) in enumerate(use)
    ]


if __name__ == "__main__":
    files = [ROOT / p for p in read(OUT / "X-lock.json")["files"]] + [
        ROOT / "calibration/v54" / q
        for q in ["capture_campaign54.py", "campaign54.py", "registerE54.py"]
    ]
    freeze(
        "E",
        design(),
        files,
        "7 independent starts fixed after engineering controls. Preserve exact triple. Require actual wave empty and global count zero before claiming reward, only observed post-reward 3000HP Unspecified objects remain admissible for later gate navigation. Separately record simultaneous signal. Require gate activated, interactive and popup, interaction receipt, new room index, ten ready observations and a neutral-to-walk probe displacement. No reset within the trial.",
    )
