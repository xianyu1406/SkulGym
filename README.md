# SkulGym 0.4.0

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

**第二代 SkulAgent 已完成 252 局冻结真机测试。** 在第一章双树精房，新 PPO 与主动防御规则均取得自由无伤击杀 18/18、已有前摇下回避反击无伤 12/12。要求指定目标首击后亲自反击的完整链条，新 PPO 通过 6/12。

[V4 实验报告与运行命令](docs/V4.md) · [逐帧回放](reports-v4/results/replay.html) · [六策略结果](reports-v4/results/RESULTS.md) · [第二代权重](reports-v4/model/actor.npz) · [检查点索引](reports-v4/results/checkpoints.csv)

双击 [View-V4.cmd](View-V4.cmd) 打开离线回放。运行 `.\Reproduce-V4.ps1` 可独立复算。原始盲测数据与后续位移修正验证分开保存。

![真机回避、反击与无伤击杀](reports-v4/results/overview.png)

## V3.5 首击任务

**SkulAgent 第一代模型已经完成冻结后的首次真机迁移。** [实验报告与复算命令](docs/V3.5.md) · [查看全部 180 局](reports-v3.5/results/episodes.html) · [分组数据](reports-v3.5/results/TABLES.md) · [部署权重](reports-v3.5/training/actor.npz)

双击 [View-Agent.cmd](View-Agent.cmd) 可离线查看逐帧对照。运行 `.\Reproduce-V35.ps1` 可以不启动游戏复核原始记录、权重及全部计分。

![SkulAgent 首次迁移实验](reports-v3.5/results/learning.png)

## V3 战斗训练场

**V3 初始角色战斗校准**　[版本指南与结论](docs/V3.md) · [76 条盲测逐帧对照](reports-v3/final/compare.html) · [验收表](reports-v3/final/VALIDATION.md) · [复算脚本](Reproduce-V3.ps1)

双击 [View-V3.cmd](View-V3.cmd) 打开本地对照器。在项目目录运行 `uv run --locked skulgym --config configs/v3/training.json --num-envs 4096` 观察双目标战斗场。V3 为显式启用的新规则，保留无配置时的旧训练场和原 15 动作接口。

![V3 战斗盲测片段](reports-v3/final/examples.png)

## V2 与历史训练场

**V2 已完成初始角色运动校准。** [实验与复现指南](docs/V2.md) · [验收结果](reports-v2/VALIDATION.md) · [交互对照](reports-v2/trajectory.html) · [直接回放第 57 号轨迹](View-V2.cmd)

在本目录执行 `.\Reproduce.ps1` 即可离线复算。使用 `Rules.load("configs/v2/motion.json")` 将校准运动接入战斗场，使用 `Rules.load("configs/v2/flat.json")` 进入单帧平地模式。默认 `Rules()` 保留原训练场数值。

Windows 上的独立二维战斗强化学习环境，面向大批量 PyTorch 采样。当前版本提供一个训练角色、一个三模式 Boss、两块单向平台和八个弹体槽。环境只做数学仿真，启动、运行和重置均无需原游戏、屏幕采集、外部输入或真实时间等待。

[打开调试器](Launch.cmd) · [接口与规则](docs/ENGINE.md) · [实测报告](reports/PERFORMANCE.md) · [所有规模与指标](reports/TABLES.md) · [默认配置](configs/arena.json)

![4096 个环境中的第 98 号场景，地面冲击处于前摇](reports/arena.png)

**阶段边界**　校准覆盖初始角色的平地动作、冲刺和特定近战受击条件。原训练场的 Boss、装备、关卡和战斗技能未校准。演示使用规则脚本，没有训练神经网络。

## 立即运行

当前工作区已配置 .venv、CUDA 依赖和 Rust release 库。双击 **Launch.cmd** 可直接观察训练场。也可以在本目录打开 PowerShell，按需执行以下任一命令。

```powershell
# 启动 4096 个环境，观察第 98 号，预演到第 63 帧后暂停
uv run --locked skulgym --num-envs 4096 --index 98 --frames 63 --paused

# 查看随附的 256 环境、900 帧动作记录
uv run --locked python tools/legacy.py --view --index 37

# 无渲染运行一次模型无关的 CUDA 采样
uv run --locked python tools/rollout.py --size 4096 --steps 128

# 跑全部测试
uv run --locked pytest -q
```

首次使用新设备、内核或线程块大小会触发 Warp 编译。无 CUDA 时可用 `--device cpu` 运行 Warp CPU。CPU 软件栈仍使用本工程锁定的 Windows 版 PyTorch。

### 调试器

| 键 | 操作 |
|---|---|
| 空格 / 句号或右箭头 | 播放暂停 / 暂停并推进一个物理帧 |
| − / + | 0.125× 到 8× 倍速 |
| [ / ] | 切换上一行或下一行，编号从 0 开始 |
| B | 开关碰撞箱、攻击范围和速度线 |
| R / S | 从片段起点回放 / 保存所有行的 NPZ 记录到当前目录 |
| Tab | 自动与手动切换，或退出回放回到训练场 |
| A、D / W / Shift / J / K | 左右移动 / 跳跃 / 冲刺 / 普攻 / 技能 |
| Esc | 关闭窗口 |

调试模式逐物理帧决策，实时批次仍在所选设备推进，手动时只接管所选行。录制每 3,600 帧开始新片段，可用 S 提前保存。载入动作文件时只在 CPU 展开选中行，保留原始动作重复语义，结束时自动验证终态。生命条、动作状态、速度、冷却、无敌帧和合法动作与内核共用状态。虚线范围是候选框或预警，实线强调生效区。[查看弹幕示例](reports/volley.png)。

## 接入 PyTorch

```python
import torch
from skulgym import SkulGym

env = SkulGym(num_envs=4096, device="cuda")
obs = env.reset(seed=123)
state = env.save_state()
scores = torch.rand(env.num_envs, env.num_actions, device=env.device)
actions = scores.masked_fill(~env.action_mask, -1).argmax(-1)
obs, reward, terminated, truncated, info = env.step(actions)
after = env.save_state()
env.load_state(state)
env.step(actions)
assert torch.equal(after["state"], env.state)

env.reset(env_ids=[2, 37])
branch = env.save_state([37])
env.load_state(branch, env_ids=[38])
```

- 默认逻辑频率 60 Hz，每个决策最多 4 帧。观测为 float32 [N, 65]，动作为 int32 或 int64 [N]，共 15 个离散动作。私有随机状态不进入观测。
- 自动重置后返回新回合观测，`info["final_observation"]` 保留结束行的终态。时间截断的价值估计应读取该字段。动作和输出与环境处于同一设备。
- 默认返回独立张量。若采样器已经预分配轨迹，使用 `reuse_buffers=True`，在下一步前用 `copy_` 保存结果。策略也可直接把动作写进 `env.actions`。可运行的实现见 [tools/rollout.py](tools/rollout.py)。
- 多线程 CPU 使用 `SkulGym(4096, "cpu", backend="rust", threads=8)`。在 CPU 上省略 backend 会运行 Warp CPU。不同后端可加载相同的可信快照。

### 调参和录制

```python
from dataclasses import replace
from skulgym import Rules, SkulGym
from skulgym.demo import spar
from skulgym.replay import Recorder, Tape

rules = replace(Rules.load("configs/arena.json"), repeat=4, dash_safe=6)
env = SkulGym(256, "cuda", config=rules, seed=123)
rec = Recorder(env)
for _ in range(300):  # 时间维，整批一次推进
    rec.step(spar(env))
rec.tape().save("sample.npz")
Tape.load("sample.npz").verify("cpu", "rust")
```

用 `uv run skulgym --replay sample.npz --index 10` 查看。训练时未显式创建 Recorder 就不会录制。动作文件含初态、整批动作、终态、配置与指纹。显式 reset 或 load_state 后应新开录制。仅保存某一条可用 `rec.tape().select(10).save("row.npz")`。

## 第一版本机结果

下表为保留的 0.1.0 数据。本次 0.2.0 的 4,096 环境同机复测在 [V2 指南](docs/V2.md)。

| 并行数 | CUDA 默认步/秒 | Rust 默认步/秒 | CUDA 复用步/秒 | CUDA 复用并筛选合法动作步/秒 |
|---:|---:|---:|---:|---:|
| 1 | 10,397 | 34,691 | 34,874 | 9,039 |
| 256 | 2,910,443 | 3,991,825 | 8,178,059 | 2,318,822 |
| 1,024 | 11,648,003 | 7,830,013 | 30,726,709 | 9,522,345 |
| 4,096 | 46,264,860 | 14,649,929 | 121,169,448 | 38,149,724 |
| 8,192 | 91,096,577 | 17,851,716 | 200,379,417 | 77,665,370 |
| 16,384 | 176,670,823 | 18,529,990 | 274,525,361 | 162,835,236 |

单位是合计环境决策步，已同步 CUDA。前三列使用预生成动作，最后一列每步在设备端按掩码选动作。所有列都不含网络推理和优化。建议从 4,096 环境开始接入训练，保留 Rust 做差分和小批量验证。[计时、实际物理帧、占用率、重置与延迟](reports/PERFORMANCE.md)和[原始数据](reports/benchmark.json)可直接核对。

## 从源码重建

当前交付在 Windows x64 验证，依赖锁也限定该平台。使用 uv、Python 3.13 和支持 CUDA 13 的 NVIDIA 驱动。Windows CUDA wheel 体积较大，首次安装请预留磁盘。构建 Rust 后端需要 Rust 和对应的链接器。本机使用工程旁工作目录内的 Rust 1.100.1 GNU 及已有 MSYS2 UCRT64 GCC。其他机器可安装 rustup 和标准 MSVC 构建工具。

```powershell
uv sync --locked
.\Build-Rust.ps1
uv run --locked python tools/generate.py --check
uv run --locked pytest -q -rs
uv run --locked ruff check src tests tools
uv run --locked ruff format --check src tests tools
uv run --locked ty check src
```

若 PowerShell 脚本策略限制运行，已在 PATH 安装 Cargo 的机器可直接运行 `cargo build --release --locked --manifest-path native/Cargo.toml`。仅使用 Warp 无需 Rust。Rust 通过源工程目录中的动态库加载。详见[模拟协议、参考来源和扩展说明](docs/ENGINE.md)。

## 工程索引

| 文件 | 责任 |
|---|---|
| [config.py](src/skulgym/config.py) / [generate.py](tools/generate.py) | 配置、限制、共享状态和配置索引 |
| [kernels.py](src/skulgym/kernels.py) / [arena.rs](native/src/arena.rs) | Warp 与 Rust 的独立物理和战斗实现 |
| [env.py](src/skulgym/env.py) / [lib.rs](native/src/lib.rs) | Tensor 接口、零拷贝共享视图、Rayon 调度 |
| [replay.py](src/skulgym/replay.py) / [viewer.py](src/skulgym/viewer.py) | 回放、单帧展开和可视化 |
| [bench.py](src/skulgym/bench.py) / [tools](tools) | 性能计时、CUPTI、稳定性与复测 |
| [tests](tests) / [reports](reports) | 自动化验证和本机结果 |

## 许可证

本仓库各分支中由 xianyu1406 持有版权的原创内容，包括 SkulGym、SkulPilot 和研究代码，采用 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE)。第三方材料仍适用各自的许可。

第 2 条不向 Anthropic、其关联方以及为其利益运行的 Claude、Claude Code 等系统授予使用权。独立用户为自身目的选择工具的例外见第 2(c) 条。
