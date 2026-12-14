# SkulGym V5.2

[研究报告](docs/V5.2.md) · [318 局逐帧回放](reports-v5.2/results/replay.html) · [成绩全表](reports-v5.2/results/RESULTS.md) · [GPU、CPU 和真机运行](docs/V5.2-RUN.md) · [独立推理](docs/V5.2-PORTABLE.md)

本轮为初始角色、普通模式、无天赋与装备的平地三树精实验。高层默认保留固定近端。建议以 urgent 副目标筛选作为下一阶段的强基线，保留原始 near、实时最近与全实体控制器。

双击 View-V52.cmd 可浏览。建议先比较主验收 #039、#177、#234 的连续接触，再看 #114、#209 出现的第三方伤害。编号按阶段独立。两套冻结文件与全部试验顺序在 reports-v5.2，旧版 README、入口、模型与归档内容不变。

```powershell
.\Reproduce-V52.ps1
```

此命令不启动游戏。带 Rust 差分和训练池搜索的完整复算请使用 `-Device cuda` 参数。
