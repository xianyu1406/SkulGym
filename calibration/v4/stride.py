"""Post-freeze AttackB candidate, built separately to keep the original engine reproducible."""

import hashlib
import shutil
import subprocess

from design import CFG, OUT, ROOT, write
from seal4 import sha, verify

# AttackB tick 2..6. 7000 / 60 with integer rounding of cumulative displacement.
WARP = """
    if s[i,L.MODE]==2:
        if s[i,L.E_BEGIN]==2:
            held=int(code%3==2)-int(code%3==1)
            w[i,8]=held if held==s[i,L.LOCK_DIR] else 0
        s[i,L.ROOT_MOVE]=0
        j_age=s[i,L.AGE]-1
        if j_age>=1 and j_age<=5:
            stride=((7000*j_age+30)//60-(7000*(j_age-1)+30)//60)
            s[i,L.X]+=stride*w[i,8]
"""
RUST = """
    if s[MODE] == 2 {
        if s[E_BEGIN] == 2 {
            let held = i32::from(key%3 == 2) - i32::from(key%3 == 1);
            w[8] = if held == s[LOCK_DIR] { held } else { 0 };
        }
        s[ROOT_MOVE] = 0;
        let j = s[AGE] - 1;
        if (1..=5).contains(&j) {
            s[X] += w[8] * ((7000*j+30)/60 - (7000*(j-1)+30)/60);
        }
    }
"""


def scenarios():
    rows = []
    for n in (16, 23, 34, 43, 50):
        for face in (1, 2):
            for move in (0, 1, 2):
                keys = (
                    [2] * n
                    + [0] * 3
                    + [9]
                    + [0] * 19
                    + [face] * 4
                    + [9 + move]
                    + [move] * 3
                    + [0] * 100
                )
                rows.append(
                    dict(
                        name=f"step{n}_{face}_{move}",
                        scene="combat",
                        rep=1,
                        seed=148 if n % 2 else 312,
                        keys=keys,
                        split="post_freeze_check",
                    )
                )
    return rows


def copy_candidate(dest, build=True):
    verify()
    dest.mkdir(parents=True, exist_ok=True)
    for sub in ("src/skulgym", "native/src", "duel-native/src", "configs/v3", "configs/v4"):
        for f in (ROOT / sub).rglob("*"):
            if f.suffix not in (".py", ".rs", ".json"):
                continue
            target = dest / f.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, target)
    for f in ("Cargo.toml", "Cargo.lock"):
        shutil.copyfile(ROOT / "duel-native" / f, dest / "duel-native" / f)
    for file, anchor, code in (
        ("src/skulgym/duel/model.py", "    K.tick(s,i,c,d)", WARP),
        ("duel-native/src/lib.rs", "    arena::tick(s, c, d);", RUST),
    ):
        f = dest / file
        s = f.read_text(encoding="utf8")
        assert s.count(anchor) == 1
        f.write_text(s.replace(anchor, anchor + code), encoding="utf8", newline="\n")
    if build:
        subprocess.run(
            [
                "cargo",
                "build",
                "--manifest-path",
                str(dest / "duel-native/Cargo.toml"),
                "--locked",
                "--release",
            ],
            check=True,
        )


def freeze():
    from datetime import datetime

    verify()
    if (OUT / "stride-lock.json").exists():
        raise FileExistsError("stride already evaluated")
    write(CFG / "stride.json", scenarios())
    write(
        OUT / "stride-lock.json",
        dict(
            locked=datetime.now().astimezone().isoformat(),
            plan=sha(CFG / "stride.json"),
            hypothesis="If direction equals locked facing at AttackB onset, move 7 units/s on ages 2-6 in place of A stride. Prior arms are excluded from grading.",
            patch=hashlib.sha256((WARP + RUST).encode()).hexdigest(),
            score="All rows. Compare player x from start-B to age 11 and hit, cast, contact within 2 ticks.",
        ),
    )


if __name__ == "__main__":
    freeze()
