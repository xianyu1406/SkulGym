"""Run configuration for the installed Steam build of Skul."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from numbers import Integral
from typing import Any, NamedTuple


class Trait(NamedTuple):
    key: str
    label: str
    maximum: int
    group: str
    effect: str


# The game's internal identifiers for Soul 1 and Soul 3 do not match their Chinese labels.
TRAITS = (
    Trait("marrow_implant", "头颅移植", 10, "头骨", "魔法攻击"),
    Trait("fast_dislocation", "迅速脱臼", 10, "头骨", "交替冷却"),
    Trait("nutrition_supply", "营养供给", 2, "头骨", "平衡型技能冷却"),
    Trait("enhance_exoskeleton", "强化外骨骼", 2, "头骨", "交替护盾"),
    Trait("strong_bone", "尖锐的骨头", 10, "身体", "物理攻击"),
    Trait("fracture_immunity", "骨折免疫", 10, "身体", "最大生命"),
    Trait("heavy_frame", "笨重的骨架", 2, "身体", "力量型减伤"),
    Trait("reassemble", "重组", 2, "身体", "首次致死时复活"),
    Trait("soul_acceleration", "锐利的精神", 10, "灵魂", "暴击率"),
    Trait("will_of_ancestor", "祖先的意志", 10, "灵魂", "精华冷却"),
    Trait("fatal_mind", "灵魂加速", 2, "灵魂", "速度型攻速与移速"),
    Trait("ancient_alchemy", "古代炼金术", 2, "灵魂", "分解收益"),
)
CAPS = tuple(t.maximum for t in TRAITS)
TRAIT_INDEX = {key: i for i, t in enumerate(TRAITS) for key in (t.key, t.label)}
type Traits = str | Mapping[str, int] | Sequence[int]
type Difficulty = int | str
CLUES = (
    "Chapter1_Entry1_2",
    "Chapter1_Boss",
    "Chapter2_Boss_Terminal",
    "Chapter4_Entry",
    "Chapter4_Adventurer",
    "BlackMarket",
)
STARTS = {
    "entry": 0,
    "castle": 0,
    "combat": 1,
    "boss": 2,
    "hidden_gate": 3,
    "dark_skul": 4,
    "emperor": 5,
}


def clue_mask(value: int | str | Sequence[str]) -> int:
    if isinstance(value, str):
        if value in ("all", "none"):
            return 63 if value == "all" else 0
        value = (value,)
    if isinstance(value, Sequence):
        return sum(1 << CLUES.index(name) for name in set(value))
    return integer(value, "clues", 0, 63)


def integer(value: object, name: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or not low <= int(value) <= high:
        raise ValueError(f"{name} 必须为 {low} 到 {high} 间的整数，收到 {value!r}")
    return int(value)


def witch_levels(value: Traits) -> tuple[int, ...]:
    if isinstance(value, str):
        if value in ("max", "full", "满级"):
            return CAPS
        if value in ("none", "空"):
            return (0,) * 12
        raise ValueError("天赋可选 none、max、名称到等级的字典，或 12 个等级")
    if isinstance(value, Mapping):
        data = [0] * 12
        seen: set[int] = set()
        for name, level in value.items():
            idx = TRAIT_INDEX.get(name)
            if idx is None or idx in seen:
                raise ValueError(f"未知或重复的魔女天赋 {name!r}")
            seen.add(idx)
            data[idx] = level
    else:
        data = list(value)
    if len(data) != 12:
        raise ValueError("请提供恰好 12 个天赋等级")
    return tuple(integer(n, t.label, 0, t.maximum) for t, n in zip(TRAITS, data, strict=True))


def mode(difficulty: Difficulty) -> tuple[int, bool]:
    if isinstance(difficulty, str):
        name = difficulty.strip().lower()
        if name in ("normal", "普通"):
            return -1, False
        if name in ("rookie", "新手"):
            return -1, True
        level = name.removeprefix("dm").removeprefix("魔镜").strip()
        if not level.isdecimal():
            raise ValueError("难度可选 normal、rookie、魔镜 0 到 10")
        difficulty = int(level)
    return integer(difficulty, "魔镜", 0, 10), False


@dataclass(frozen=True, slots=True)
class RunConfig:
    difficulty: Difficulty = "normal"
    traits: Traits = "none"
    start: str = "entry"
    chapter: int = 1
    frame_skip: int = 4
    fps: int = 0
    max_steps: int = 54_000
    goal: str = "run"
    skip_story: bool = True
    clues: int | str | Sequence[str] | None = None
    cleared_through: int | None = None
    wins: int | None = None

    def __post_init__(self) -> None:
        dm, _ = mode(self.difficulty)
        object.__setattr__(self, "traits", witch_levels(self.traits))
        integer(self.chapter, "chapter", 1, 5 if dm < 0 else 6)
        integer(self.frame_skip, "frame_skip", 1, 120)
        integer(self.max_steps, "max_steps", 1, 100_000_000)
        integer(self.fps, "fps", 0, 500)
        if not isinstance(self.skip_story, bool):
            raise ValueError("skip_story must be a boolean")
        if self.start not in STARTS:
            raise ValueError(f"start 可选 {', '.join(STARTS)}")
        if self.clues is not None:
            object.__setattr__(self, "clues", clue_mask(self.clues))
        if dm < 0 and (
            self.start in ("hidden_gate", "dark_skul", "emperor")
            or self.clues
            or self.cleared_through is not None
            or self.wins is not None
        ):
            raise ValueError("隐藏线索、魔镜历史和第六章专用起点只适用于魔镜模式")
        if STARTS[self.start] >= 3 and self.chapter not in (1, 6):
            raise ValueError("第六章专用起点不能与指定的其他章节组合")
        if self.start == "dark_skul" and self.clues not in (None, 63):
            raise ValueError("黑暗小骨专项需要全部六条线索。练习收集或开门请使用 hidden_gate")
        if self.cleared_through is not None:
            integer(self.cleared_through, "cleared_through", max(dm - 1, -1), 10)
        if self.wins is not None:
            integer(self.wins, "wins", self.history_level + 1, 1000000)
        if self.start in ("combat", "castle") and self.chapter != 1:
            raise ValueError("castle 与 combat 仅用于第一章")
        if self.goal not in ("run", "room", "boss"):
            raise ValueError("goal 可选 run、room、boss")

    @property
    def history_level(self) -> int:
        if self.cleared_through is not None:
            return int(self.cleared_through)
        return max(-1, mode(self.difficulty)[0] - 1)

    def payload(self, seed: int) -> dict[str, Any]:
        dm, rookie = mode(self.difficulty)
        chapter = (
            6 if STARTS[self.start] >= 3 else 0 if self.start == "castle" else int(self.chapter)
        )
        clues = (
            (63 if self.start == "dark_skul" else 0)
            if self.clues is None
            else clue_mask(self.clues)
        )
        wins = (
            max(self.history_level + 1, 2 if chapter == 6 else 0)
            if self.wins is None
            else int(self.wins)
        )
        return {
            "difficulty": dm,
            "rookie": rookie,
            "traits": list(self.traits),
            "chapter": chapter,
            "start": STARTS[self.start],
            "history": dm >= 0,
            "clearedThrough": self.history_level,
            "wins": wins,
            "clues": clues,
            "seed": integer(seed, "seed", -(2**31), 2**31 - 1),
            "skipStory": self.skip_story,
            "fps": int(self.fps),
        }
