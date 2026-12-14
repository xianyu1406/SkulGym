"""Real game regression suite. Uses the same public API as an agent."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import gymnasium as gym
from gymnasium.utils.env_checker import check_env

from .client import ROOT, digest
from .config import CAPS, TRAITS, RunConfig
from .env import SkulEnv
from .spaces import State, buttons


def require(test: object, message: str) -> None:
    if not test:
        raise AssertionError(message)


def verify(report: Path | None = None) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    env = SkulEnv(RunConfig(start="combat", frame_skip=8))
    started = time.monotonic()

    def reset(case: str, **options: Any) -> State:
        obs, i = env.reset(seed=12345, options=options)
        require(env.observation_space.contains(obs), "Bad reset observation")
        s = i["state"]
        require(not s["blocked"], f"Input blocked at {case}")
        row = {
            k: s[k]
            for k in (
                "difficulty",
                "rookie",
                "chapter",
                "stage",
                "path",
                "map",
                "seed",
                "traits",
                "maxHp",
                "clues",
                "hiddenDoor",
                "hiddenSeen",
                "enemyNames",
                "wins",
                "clearedLevel",
            )
        }
        row.update(case=case, dark_tech_count=len(s["tech"]))
        rows.append(row)
        print(f"{len(rows):02}  {case}   {s['chapter']} / {s['map']}   HP {s['hp']:g}", flush=True)
        return s

    def step(*keys: str) -> State:
        obs, reward, done, trunc, i = env.step(buttons(*keys))
        require(env.observation_space.contains(obs), "Bad step observation")
        require(not trunc and (not done or i["reason"] == "death"), "Unexpected end")
        require(abs(reward - sum(i["rewards"].values())) < 1e-6, "Incorrect reward")
        return i["state"]

    result: dict[str, Any] = {"bridge_sha256": digest(ROOT / "bin/SkulGym.dll"), "cases": rows}
    with env:
        first = reset("第一章固定种子")
        result["game"] = env.session.status["version"]
        result["gymnasium"] = gym.__version__
        status = env.session.call("status")
        result["caps"] = status["caps"]
        result["labels"] = status["names"]
        result["isolated"] = status["isolated"]
        require(tuple(status["caps"]) == CAPS, "Unexpected limits")
        a = step("right")
        require(a["frame"] == 8 and a["x"] > first["x"], "Movement/step failed")
        b = step("jump", "right")
        require(b["vy"] > 0, "Jump did not take effect")
        reset("重复种子")
        c = step("right")
        require(a["map"] == c["map"] and abs(a["x"] - c["x"]) < 0.001, "Seed/position mismatch")
        reset("新手", difficulty="rookie")
        for d in range(11):
            s = reset(f"魔镜 {d}", difficulty=d, traits="max")
            require(s["maxHp"] == 150 and s["difficulty"] == d, "Wrong mode or HP")
            step("right")
        for t in TRAITS:
            s = reset("单项 · " + t.label, traits={t.key: t.maximum})
            require(sum(s["traits"]) == t.maximum, "Trait isolation")
        reset(
            "自定义历史",
            difficulty=0,
            cleared_through=10,
            wins=24,
            traits={"骨折免疫": 4, "重组": 1},
        )
        for d in ("normal", 6):
            reset(f"{d} 城堡", difficulty=d, start="castle", traits="max")
            for chapter in range(1, 6 if d == "normal" else 7):
                reset(
                    f"{d} 章节 {chapter}",
                    difficulty=d,
                    start="entry",
                    chapter=chapter,
                    traits="max",
                )
                step("right")
        for d in ("normal", 10):
            for chapter in range(1, 6):
                s = reset(
                    f"{d} 首领 {chapter}", difficulty=d, start="boss", chapter=chapter, traits="max"
                )
                require(s["enemyNames"], "No boss loaded")
                step("right")
        for traits in ("none", "max"):
            reset(
                "死亡" if traits == "none" else "重组", difficulty=10, traits=traits, frame_skip=24
            )
            for n in range(170):
                s = step("right") if n < 5 else step()
                if s["outcome"] or s["revives"]:
                    break
            rows[-1].update(end=s["outcome"], revives=s["revives"], frames=s["frame"])
            if traits == "none":
                require(s["outcome"] == "death", "Expected a real death")
            else:
                require(s["revives"] >= 1 and not s["outcome"], "Expected a real revive")
        reset("死亡与复活测试后重新开局")
        for _ in range(12):
            s = step("right")
        require(s["chapter"] == "Chapter1" and not s["blocked"], "Previous death leaked into reset")
        for clues in (31, 63):
            s = reset(
                f"机关 · {clues.bit_count()} 条线索",
                difficulty=2,
                start="hidden_gate",
                clues=clues,
                traits="max",
            )
            for n in range(120):
                s = step("left", "interact") if s["x"] < -8 and n % 2 else step("left")
                if s["hiddenSeen"]:
                    break
            rows[-1]["triggered"] = s["hiddenSeen"]
            require(s["hiddenSeen"] == (clues == 63), "Wrong encounter condition")
        for kind, d in (("dark_skul", 10), ("dark_skul", 0), ("emperor", 2)):
            s = reset(f"{kind} · 魔镜 {d}", difficulty=d, start=kind, traits="max")
            initial = s["damage"]
            for n in range(180):
                keys = []
                if s["enemies"]:
                    keys.append("left" if s["enemies"][0] < 0 else "right")
                if n % 2:
                    keys.append("attack")
                if n % 10 == 1:
                    keys.append("skill1")
                if n % 10 == 4:
                    keys.append("jump")
                s = step(*keys)
                if s["outcome"] or (s["taken"] and s["damage"] > initial):
                    break
            rows[-1].update(damage=s["damage"] - initial, taken=s["taken"], frames=s["frame"])
            require(s["damage"] > initial and s["taken"] > 0, "Could not confirm two-way combat")
        reset("回到普通模式", difficulty="normal")
        require(not env.state["clues"] and not env.state["hiddenSeen"], "Clue state leaked")
        before_menu = step("inventory")
        require(before_menu["blocked"] or before_menu["dialogue"], "Inventory was not opened")
        reset("背包打开时重置")
        require(step("right")["x"] > first["x"], "Inventory retained control after reset")
        print("Gymnasium check_env", flush=True)
        with gym.make("Skul-v0", session=env.session, config=RunConfig(start="combat")) as checked:
            check_env(checked.unwrapped, skip_render_check=True, skip_close_check=True)
        result["gymnasium_check"] = True
    result["save_unchanged"] = env.session.save_unchanged
    result["plugin_removed"] = not env.session.bridge.exists()
    result["duration_s"] = round(time.monotonic() - started, 2)
    result["passed"] = len(rows)
    require(result["save_unchanged"] and result["plugin_removed"], "Cleanup check")
    if report:
        report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"{len(rows)} 项真机检查通过，正式存档校验一致，临时插件已移除。", flush=True)
    return result
