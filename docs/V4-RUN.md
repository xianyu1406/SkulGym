# SkulGym V4 运行与复算

[返回实测报告](V4.md) · [打开离线回放](../reports-v4/results/replay.html) · [按策略和考试查看指标](../reports-v4/results/RESULTS.md)

## 直接使用

Windows x64 上在解压后的 SkulGym 目录操作。双击 [View-V4.cmd](../View-V4.cmd) 即可查看本地回放，浏览器无需联网。上方为原始真机遥测，下方为冻结时的独立仿真。选择 #027、#028、#068、#039、#026、#018 可分别查看完整链、无接触、次要威胁、受伤、规则对照及首次分歧。可拖动、调速、空格暂停、方向键逐帧，点击标记跳转事件。完整原始记录位于 reports-v4/live，叠加了冻结脚本的观测和输出。

使用 uv、Python 3.13 与项目锁文件。下列命令仅处理离线文件，不启动游戏。CPU 复算不需要 Rust 或 CUDA 设备。CUDA 模式还要有可编译 Rust 2024 的工具链。原始清单校验需要保留归档附带的两个独立采集 DLL，它们不会在离线复算时加载。

```powershell
uv sync --locked
.\Reproduce-V4.ps1
.\Build-Rust.ps1
.\Build-Duel.ps1
.\Reproduce-V4.ps1 -Device cuda
uv run --locked pytest -q -rs
node calibration/v4/check_replay.cjs
```

最后一行是可选的 Node 回放逻辑检查，使用内存画布遍历全部帧、筛选与示例跳转。CPU 和 CUDA 均从头计算准备前缀、复演控制与盲测、验证权重、配对结算和逐文件比对。PyTorch 的 CPU 与 GPU 随机生成器不同，CPU 重放同一批[初始速度抽样](../reports-v4/results/speeds.json)，不读取真机未来状态。结果写至 reports-v4/recomputed。追加位移修正验证由 [stride_check.py](../calibration/v4/stride_check.py) 在独立进程和工作目录中构建，不改原封存内核。训练不依赖真机、原游戏文件或其 DLL。

本机主项目 [153 项通过](../reports-v4/tests.txt)，包含 19 项持续战斗专项及 CPU、CUDA 模型加载闭环测试。旧独立采集项目 [58 项通过](../reports-v4/logs/v35-live-tests.txt)。两套战斗后端对照覆盖 521 行、每批 1/2/4 帧、190 次决策及快照恢复，另核对真实按键序列。另附 [CUDA 复算日志](../reports-v4/logs/final-cuda.txt)、[CPU 复算日志](../reports-v4/logs/reproduce-cpu.txt)、[回放检查](../reports-v4/logs/viewer.txt)。回放检查覆盖绘图指令与控制逻辑，没有做浏览器像素比对。

## 在 GPU 环境运行模型

```python
import json
from pathlib import Path
from skulgym.agent2 import SkulAgent2
from skulgym.duel.env import Duel

cases = json.loads(Path("configs/v4/exams.json").read_text(encoding="utf8"))["validation"]
env = Duel(cases, 4096, device="cuda", repeat=4, seed=4096)
player = SkulAgent2("reports-v4/model/actor.npz", device="cuda")
obs = env.reset()
for _ in range(90):
    obs, reward, terminated, truncated, info = env.step(player(obs))
```

Duel 接受一批模型类别，传入形状为 N 的 int64 张量。返回下一观测、奖励、终止、截断和包含当次有效帧数、承伤、命中及终态观测的字典。默认自动重置。保存长期轨迹时复制引用的缓冲区。底层 Engine.tick 接受引擎码，和 0 至 8 的类别有区别。Duel.save 与 load 覆盖物理状态、已绑定目标、历史、时钟、累计损失和随机状态。可通过 reset 的 mask 参数只重置部分行。

精简的独立策略包只需 Python 和 NumPy。解压后运行 `python portable.py`，用第 27 局真实在线输入复核 49 次输出。在线调用 Agent.decide 时按四帧节奏传入可观测字典及上周期脚底横向位移除以实际时间的速度。第一次速度为零，各局开始要调用 reset。原始字典字段参考 example.json 和 signals.py。接口不驱动游戏、不加载 PyTorch。完整工程另有 [PyTorch 权重](../reports-v4/model/agent.pt) 和 [NumPy 部署权重](../reports-v4/model/actor.npz)。

## 重跑训练和断点续训

每次训练强制使用新目录。以下命令复原本轮预算和种子。训练输出的统计可对照，不对不同硬件、驱动或库版本作逐比特承诺。

```powershell
uv run --locked python calibration/v4/train.py --out reports-v4/rerun-smoke --updates 5 --stages 2 3 4 --every 1
uv run --locked python calibration/v4/train.py --out reports-v4/rerun-ppo2 --repeat 2
uv run --locked python calibration/v4/train.py --out reports-v4/rerun-ppo4 --repeat 4
uv run --locked python calibration/v4/train.py --out reports-v4/rerun-response --warm reports-v4/rerun-ppo4/agent.pt --lr 0.00045 --updates 96 --stages 0 0 0 --repeat 4 --response --seed 49315 --every 6
uv run --locked python calibration/v4/train.py --out reports-v4/rerun-target --warm reports-v4/rerun-ppo4/agent.pt --lr 0.00065 --updates 148 --stages 0 0 0 --repeat 4 --target --seed 14915 --every 6
uv run --locked python calibration/v4/resume.py reports-v4/target4/checkpoints/update-0144.pt --out reports-v4/rerun-resume
```

[检查点索引](../reports-v4/results/checkpoints.csv) 共 102 条，含冒烟 5、两帧 25、四帧 25、回击 17、指定目标 26 和追加恢复测试 4。每次训练保留 settings.json、prefixes.json、train.jsonl、checkpoints、agent.pt、actor.npz 和 summary.json，标准输出位于各训练目录或 reports-v4/logs。训练器按检查点周期和阶段边界落盘，逐轮指标全保留。检查点含模型、优化器、环境快照与 CUDA 随机状态。

封存训练器直接使用 --resume 会把生成器的主机状态也加载到显存。首次失败日志保留在 [resume4.log](../reports-v4/logs/resume4.log)。**续训使用独立的 [resume.py](../calibration/v4/resume.py)**，仅在恢复时将状态字节转回 CPU，不改冻结源码。先做过 36 至 42 轮缩短日程的冒烟测试，再按原日程从 144 轮恢复至 148 轮。后者 12 个网络参数张量最大绝对差 0，CUDA 随机状态和历史完全相同，详见[恢复对照](../reports-v4/resume-exact/check.json)。续训只使用本人信任的检查点。旧权重和这两次恢复测试不参与正式模型选择。

## GPU 性能复测

```powershell
uv run --locked python calibration/v4/benchmark.py
```

冻结第二代模型贪心前向、Duel 四帧 CUDA Graph、自动重置和计数，预热 128 个批次。每 96 批同步一次，计时至少 2.5 秒。物理帧按实际推进量求和。单独的 reset 计时为 300 次显式全批重置的同步均值，不复用自动重置的 CUDA Graph。[原始结果](../reports-v4/results/benchmark.json) 保留样本数、各档汇总和统计口径。整卡峰值是 NVML 采样峰值，包含桌面和其他进程。GPU、整机 CPU 和本进程归一化占用均为百分数。

| 环境数 | 决策步/s | 物理帧/s | 批 step ms | 批 reset ms | PyTorch / 整卡 MiB | GPU % | CPU 整机 / 本进程 % |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1,458 | 5,801 | 0.686 | 2.57 | 32.1 / 5250 | 62.0 | 16.8 / 3.1 |
| 256 | 372,945 | 1,484,311 | 0.686 | 2.54 | 32.8 / 5232 | 75.5 | 12.5 / 2.7 |
| 1,024 | 1,378,528 | 5,486,200 | 0.743 | 2.81 | 34.8 / 5226 | 78.8 | 11.8 / 2.3 |
| 4,096 | 5,131,135 | 20,420,845 | 0.798 | 2.62 | 44.1 / 5268 | 83.1 | 13.0 / 2.2 |
| 8,192 | 9,065,697 | 36,079,857 | 0.904 | 2.56 | 54.4 / 5281 | 89.1 | 14.5 / 2.1 |
| 16,384 | 13,671,093 | 54,408,255 | 1.198 | 2.57 | 77.5 / 5312 | 89.5 | 10.3 / 1.7 |

上表是采样吞吐。含 PPO 更新时，正式实验每秒约 18.3 万至 21.4 万决策步。结果适用于该小型网络、当前双敌场景和本机运行状态。

## 单独重做真机测试

只在版本匹配、游戏未运行、没有遗留同名插件并已安装原有采集依赖的本地环境中使用。沿用原版客户端位置和采集环境的配置。下列命令会实际启动独立客户端，执行已公开的 252 局，属于重复验证，不再是新盲测。使用新目录保存，不覆盖首次记录。

```powershell
Set-Location calibration/v4live
uv sync --frozen
uv run --frozen python run_duel.py ../../reports-v4/rerun-live
```

训练工程与真机包具有不同的 Python 环境。新包包含锁定的 C# 插件和哈希，启动前检查 build 和 DLL，拒绝接管现有进程或遗留插件。每局记录设置、准备、初始帧、决策及逐帧事件，结束核对两份存档与临时插件。每个试验的源文件相对路径由 [真机索引](../reports-v4/results/index.csv) 给出，根目录为 reports-v4/live。完整文件索引按 source/file 相对于 reports-v4 解析。所有复算都可离线进行，新真机采集不属于复算前置条件。
