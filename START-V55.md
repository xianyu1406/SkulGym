# SkulGym V5.5

[中文报告](docs/V5.5.md) · [方法与限制](docs/V5.5-METHOD.md) · [运行与复算](docs/V5.5-RUN.md) · [独立模型](docs/V5.5-PORTABLE.md) · [逐帧回放](reports-v5.5/results/replay.html) · [V5.4](START-V54.md)

在工程根目录运行 `.\Reproduce-V55.ps1`。观察真实记录使用 `.\View-V55.cmd`。实验版本以本入口为准，历史包元数据保持原样。控制端是原生遥测和实时推理，未实现纯屏幕视觉操作。

先看 K 首次回归和 K1 修复复测的区别，再看 S1 未参与本轮策略开发的四类房间。T1 从第一房开始计分，所有分配均保留。`results/rooms.csv` 适合逐房核查，`results/episodes.csv` 是按完整尝试计分的入口。
