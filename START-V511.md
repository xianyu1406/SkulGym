# SkulGym V5.1.1

[实验结论与失败案例](docs/V5.1.1.md) · [真机和模拟逐帧回放](reports-v5.1.1/results/replay.html) · [分组成绩](reports-v5.1.1/results/RESULTS.md) · [复算与代码入口](docs/V5.1.1-RUN.md) · [推理包说明](docs/V5.1.1-PORTABLE.md)

建议 V5.2 默认采用固定近端 near 与冻结 V5 底层。首次接管选最近的绑定敌人，确认目标死亡后强制切换。此次在新真机 72 次分配中全部双杀、67 局无伤。主动选敌保留为实验分支。原版本文件和 README 保持原状。

Windows 本地可双击 View-V511.cmd 查看全部 816 局。时机 #018 与 #063 为同起点的原时刻和提前 8 帧接管。验收 #542、#563 有首杀后同一攻击实例的回避接触。验收 #277 是保留的技术异常。

在工程根目录的 PowerShell 中运行下方命令，不需要启动游戏。默认 CPU 复算，第二条命令额外执行 CUDA 训练池搜索与 Rust 差分。两条命令均保留已封存模型。

```powershell
.\Reproduce-V511.ps1
.\Reproduce-V511.ps1 -Device cuda -FullSearch
```
