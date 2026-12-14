# SkulGym V5.3

[中文研究报告](docs/V5.3.md) · [方法与复核说明](docs/V5.3-METHOD.md) · [运行与复算](docs/V5.3-RUN.md) · [独立推理包](docs/V5.3-PORTABLE.md)

- [主试验与诊断回放](reports-v5.3/results/replay.html) 包含 300 局首次部署、32 局时机诊断和 12 局独立续观的三杀前部分。建议先看主试验 #004、#052、#091。
- [追加机制实验](reports-v5.3/coast-replay.html) 可比较 48 对真实回合，先看 R00 重复 2 的 rule 配对，在第 177 帧检查普攻是否打断冲刺回避。
- [逐组成绩](reports-v5.3/results/RESULTS.md) 与 [专项结果](reports-v5.3/coast-summary.csv) 各自保留。建议 V5.4 主基线先使用 rule。rule_hold 是表现突出的专项候选，neural 是继续训练的全实体分支。

在本目录的 PowerShell 中运行以下命令复算。无需启动 Steam。

```powershell
.\Reproduce-V53.ps1
```

完整 CUDA 和 Rust 校验加 -Device cuda。原入口和原始版本文件未改动。
