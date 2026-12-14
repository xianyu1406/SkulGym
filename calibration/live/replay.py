"""Verify a recorded transition stream without launching Skul.

uv run --frozen python replay.py [some-trace.jsonl]
"""

from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np

from skulgym import Reward
from skulgym.spaces import button_mask, observation, observation_space


def replay(path: Path) -> None:
    space = observation_space()
    reward = Reward()
    count = 0
    total = 0.0
    with (
        gzip.open(path, "rt", encoding="utf8")
        if path.suffix == ".gz"
        else path.open(encoding="utf8")
    ) as file:
        last = json.loads(next(file))["reset"]
        print(
            f"离线轨迹   {last['chapter']}   魔镜等级字段 {last['difficulty']}   种子 {last['seed']}"
        )
        for raw in file:
            row = json.loads(raw)
            state = row["state"]
            button_mask(np.asarray(row["action"]))
            if (
                not space.contains(observation(state))
                or state["frame"] - last["frame"] != row["frames"]
            ):
                raise ValueError(f"状态形状或帧间隔异常，记录 {count + 1}")
            # The log records whether the one-off room-clear bonus was awarded.
            parts = reward.calculate(last, state, cleared=bool(row["rewards"]["clear"]))
            if not math.isclose(sum(parts.values()), row["reward"], abs_tol=1e-6):
                raise ValueError(f"默认奖励与轨迹不一致，记录 {count + 1}")
            total += sum(parts.values())
            count += 1
            last = state
    print(
        f"检查通过   {count} 步   {last['frame']} 帧   击杀 {last['kills']}   造成伤害 {last['damage']:g}"
        f"   受到伤害 {last['taken']:g}   累计奖励 {total:.2f}"
    )


if __name__ == "__main__":
    replay(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("sample.jsonl.gz"))
