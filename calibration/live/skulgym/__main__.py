"""Chinese command-line interface to the same Gymnasium environment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .client import GameError
from .config import CLUES, STARTS, TRAITS, RunConfig, Traits
from .demo import chase
from .env import SkulEnv
from .verify import verify


def parse_traits(value: str) -> Traits:
    if value.startswith(("{", "[")):
        return json.loads(value)
    if "," in value:
        return tuple(int(v.strip()) for v in value.split(","))
    return value


def catalog() -> None:
    print("\n模式    normal 普通    rookie 新手    0–10 魔镜")
    print("起点    castle 城堡    entry 章节入口    combat 第一章首个战斗房")
    print("        boss 章末首领    hidden_gate 机关    dark_skul 黑暗小骨    emperor 皇帝")
    print("\n顺序    系别    天赋（上限）              API 键")
    for i, t in enumerate(TRAITS, 1):
        print(f" {i:2}     {t.group}    {t.label}（{t.maximum}）  {t.key}   {t.effect}")
    print("\n隐藏线索位从低到高为", ", ".join(CLUES))


def run(cfg: RunConfig, seed: int, window: bool, trace: Path | None) -> None:
    print("\n启动 Steam 游戏本体。首次加载约需十几秒。按 Ctrl+C 可结束。", flush=True)
    print("演示使用简单追敌规则，仅用于检查环境。")
    env = SkulEnv(cfg, window=window)
    log = trace.open("x", encoding="utf8") if trace else None
    total = 0.0
    try:
        with env:
            _, info = env.reset(seed=seed)
            s = info["state"]
            print(f"{info['game_version']}  {s['chapter']}  {s['map']}   种子 {s['seed']}")
            print("天赋", s["traits"], "  线索", s["clues"].bit_count(), "/ 6")
            if log:
                log.write(json.dumps({"reset": s}, ensure_ascii=False) + "\n")
            for n in range(cfg.max_steps):
                action = chase(s, n)
                _, reward, term, trunc, info = env.step(action)
                s = info["state"]
                total += reward
                if log:
                    log.write(
                        json.dumps(
                            {"action": action.tolist(), "reward": reward, **info},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                if n % 30 == 0 or term or trunc:
                    print(
                        f"第 {s['frame']:5} 帧  HP {s['hp']:5.0f}/{s['maxHp']:.0f}   伤害 {s['damage']:6.0f}   "
                        f"受伤 {s['taken']:5.0f}   击杀 {s['kills']:3}   累计奖励 {total:7.2f}   "
                        f"{', '.join(s['enemyNames'][:2])}",
                        flush=True,
                    )
                if term or trunc:
                    print("本轮结束", info["reason"])
                    break
    finally:
        if log:
            log.close()
        if env.session.save_unchanged:
            print("正式存档与启动前一致。")


def wizard() -> None:
    print("SkulGym 1.0    本地训练环境试跑")
    catalog()
    mode = input("\n模式 [normal]  ").strip() or "normal"
    start = input("起点 [combat]  ").strip() or "combat"
    chapter = int(input("章节 [1]  ").strip() or "1") if start in ("entry", "boss") else 1
    traits = parse_traits(
        input("天赋可填 none、max 或上方顺序的 12 个逗号分隔等级 [max]  ").strip() or "max"
    )
    clues = (
        input("机关前已有线索掩码，0 到 63 [63]  ").strip() or "63"
        if start == "hidden_gate"
        else None
    )
    seed = int(input("地图种子 [12345]  ").strip() or "12345")
    window = input("显示游戏窗口？输入 y 开启，回车使用无画面模式  ").strip().lower() == "y"
    cfg = RunConfig(
        difficulty=mode,
        traits=traits,
        start=start,
        chapter=chapter,
        clues=int(clues) if clues is not None else None,
        frame_skip=6,
        max_steps=300,
        fps=60 if window else 0,
    )
    run(cfg, seed, window, None)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m skulgym", description="SkulGym 本地游戏环境")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("catalog", help="离线查看配置、天赋和线索")
    sub.add_parser("wizard", help="交互式选择起点并试跑")
    v = sub.add_parser("verify", help="全套真机检查")
    v.add_argument("--report", type=Path)
    d = sub.add_parser("demo", help="用规则策略试跑一局")
    d.add_argument("--difficulty", default="normal", help="normal、rookie 或 0–10")
    d.add_argument("--start", choices=tuple(STARTS), default="combat")
    d.add_argument("--chapter", type=int, default=1)
    d.add_argument("--traits", default="max", help="none、max 或 12 个逗号分隔等级")
    d.add_argument("--clues", type=int, help="6 位线索掩码，0–63")
    d.add_argument("--cleared-through", type=int)
    d.add_argument("--wins", type=int)
    d.add_argument("--frames", type=int, default=6)
    d.add_argument("--steps", type=int, default=300)
    d.add_argument("--seed", type=int, default=12345)
    d.add_argument("--window", action="store_true")
    d.add_argument("--trace", type=Path, help="将轨迹写入新的 JSONL 文件")
    args = parser.parse_args()
    try:
        if args.cmd == "catalog":
            catalog()
        elif args.cmd == "wizard":
            wizard()
        elif args.cmd == "verify":
            verify(args.report)
        else:
            cfg = RunConfig(
                difficulty=args.difficulty,
                traits=parse_traits(args.traits),
                chapter=args.chapter,
                frame_skip=args.frames,
                max_steps=args.steps,
                fps=60 if args.window else 0,
                start=args.start,
                clues=args.clues,
                cleared_through=args.cleared_through,
                wins=args.wins,
            )
            run(cfg, args.seed, args.window, args.trace)
    except KeyboardInterrupt:
        print("\n已停止试跑。")
    except (GameError, OSError, ValueError) as err:
        parser.exit(1, f"\n启动或运行失败\n{err}\n")


if __name__ == "__main__":
    main()
