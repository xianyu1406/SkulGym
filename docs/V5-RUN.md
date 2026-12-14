# V5.0 运行与复算

[返回报告](V5.md) · [交互回放](../reports-v5/results/replay.html) · [候选网络](../reports-v5/model/agent.pt) · [V4.1 基线](../reports-v4.1/model/agent.pt)

## 环境

Windows x64、Python 3.13、uv 与项目锁文件。CUDA 验证另需兼容当前 PyTorch 和 Warp 的 NVIDIA 驱动、支持 Rust 2024 的工具链。当前工作区脚本可使用 work 目录的项目级 Rust 安装。解压后在 SkulGym 目录执行。V5 使用新入口，保留原 3,185 个历史文件的内容和相对位置，未改根目录默认启动器。

```powershell
uv sync --locked
.\Reproduce-V5.ps1
.\Build-Rust.ps1
.\Build-Duel.ps1
.\Build-Duel41.ps1
.\Build-Twin.ps1
uv run --locked pytest -q -rs
.\Reproduce-V5.ps1 -Device cuda -FullSearch
node calibration/v5/check_view.cjs
```

默认 CPU 命令复算 V5 的物理、策略和结果，验证旧资产、浏览器回放数据和真实记录，无需启动原游戏。不加载采集插件，但完整性检查需要保留归档中的原插件文件。CUDA 模式编译 twin-native 且对照 Rust。FullSearch 另在 GPU 上重新枚举全部示范候选。普通复算已经会恢复所有入选示范快照、回放四个动作并核对自动接管后的终局。新文件写至 reports-v5/recomputed。原始数据不覆盖。Node 命令为可选的内存画布遍历及筛选测试，不依赖联网和游戏。

[主工程测试记录](../reports-v5/logs/tests.txt) · [旧版 V4.1 重算](../reports-v5/logs/v41-proof.txt) · [公开基线重算](../reports-v5/logs/baseline.txt)。原版 V4.1 复算仍可独立运行 `.\Reproduce-V41.ps1`。

## 运行 GPU 策略

```python
from pathlib import Path
import json
import torch
from skulgym.twin.graph import FastTwin
from skulgym.agent5 import SkulAgent5

cases = json.loads(Path("configs/v5/val.json").read_text(encoding="utf8"))
env = FastTwin(cases, n=4096, device="cuda", repeat=4, horizon=720)
agent = SkulAgent5("reports-v5/model/agent.pt", "cuda")
obs = env.reset()
for _ in range(180):
    obs, reward, terminated, truncated, info = env.step(agent(obs))
```

替换权重路径为 reports-v4.1/model/agent.pt 可运行冻结基线。默认按接管时最近的活体初始化优先槽。正式两种绑定可在 [batch5.py](../calibration/v5/batch5.py) 中用 pair(prepare(cases)) 构造完整的两倍初态池，通过 bank 传入环境。每对共享物理与随机状态，只翻转优先槽。精确按顺序评测时设置 auto=False 并显式传入 reset 的 index。提前接管时为相应行设置 limits=736。环境接受 N 维 int64 模型类别张量，不直接接受游戏按键码。

FastTwin 是 [冻结版 Twin](../src/skulgym/twin/env.py) 的 CUDA Graph 兼容子类，终局生命张量通过设备内 stack 构造。首次捕获遇到主机索引分配失败，运行轨迹和评分保持不变，已用逐帧、逐字段对照测试验证。默认每 4 帧决策，只自动重置发生双杀、玩家死亡或达到时限的行。step 返回的 info 保存重置前的 terminal、terminal_hp、deaths、original、slot、first、post、accumulated 和 log。复用缓冲区的长期记录应先 clone。用 save 和 load 可保存并恢复物理、随机流、历史、优先目标和统计。

事件张量的前 33 列沿用 V4.1 物理槽，列 33、34 为帧前和帧后优先槽，35 是本帧归因击杀位集，36 至 38 是冲刺冷却、连冲窗口及成功使用记录。两个实体的生命、位置与动作实例始终按固定 A、B 记录。表中时间从接管后第一个物理帧算起。

## 精简包

SkulAgent-5.0.zip 内含 frozen 和 candidate 两套权重及样例。解压后安装 NumPy，运行 `python portable5.py` 核验。每局固定两个出生 ID。每次 decision 返回四帧指令。每完成一帧就调用 tick 传入成功冲刺、是否就绪与死亡证据，即使中途发生切换也先执行余下的指令。正生命扣至零、施伤者为玩家、同实体死亡回调三者必须同时成立。示例中的事件和预期动作只供核验，真机推理使用实时状态。

## 搜索与训练

正式训练完成后可以用新目录复跑。原始教学集与模型不变。

```powershell
uv run --locked python calibration/v5/learn5.py --out reports-v5/rerun-model
```

训练脚本先验证首轮真机已安全结束与示范数据有效，只在模拟器内训练。冻结模型的扩展输入权重初始化为零，训练分别比较原 72 维、完整 80 维两种设置。每次运行的 settings、imitation、train、检查点和导出模型保留在独立子目录。目录 search 是预跑，完整的训练数据来自 teacher。每个更新的 loss、策略损失、价值损失、熵、梯度、示范损失、双杀和伤害见 [training.csv](../reports-v5/results/training.csv)。完整重搜使用 FullSearch 参数。

## 真机重复验证

仅在已安装原有用户游戏和采集依赖的匹配 Windows 环境执行。下列命令会实际启动隔离客户端，应依次运行。若已有玩家进程或同名插件，启动器会停止，保留现有进程。正式记录已经公开，重跑属于回归实验。新目录要求不存在。

```powershell
Set-Location calibration/v4live
uv sync --frozen
uv run --frozen python ../v5/live5.py first --folder ../../reports-v5/rerun-first
uv run --frozen python ../v5/live5.py final --folder ../../reports-v5/rerun-final
uv run --frozen python ../v5/cold5.py ../../reports-v5/rerun-cold
```

采集端复用独立 NumPy 环境和临时插件，检查进程、游戏版本与文件指纹。原始文件可按 [raw-index.csv](../reports-v5/results/raw-index.csv) 中的 stage 与 file 在 reports-v5 下定位。主分析见 [episodes.csv](../reports-v5/results/episodes.csv)。追加冷却对照与对应冻结回归按相同的优先槽和重复编号在 [cold-all.csv](../reports-v5/results/cold-all.csv) 汇合，按 policy 区分，frozen 来自 first 会话，另两组来自 cold 会话。不同会话复用从 0 开始的编号，查看时保留阶段标记。
