# SkulGym 5.4

[研究报告](docs/V5.4.md) · [复算](docs/V5.4-RUN.md) · [方法和误差](docs/V5.4-METHOD.md) · [部署](docs/V5.4-PORTABLE.md) · [回放](reports-v5.4/results/replay.html) · [V5.3 原入口](START-V53.md)

进入 SkulGym 解压目录，使用 `.\Reproduce-V54.ps1` 离线复算。通过 `View-V54.cmd` 观察真实传感器记录。此目录沿用历史发行版的工程元数据，阶段版本由本入口和 configs/v5.4 标识。原有历史入口、模型与旧成绩保持不变。

建议同层防御用 rule_hold，混合选敌用 nearest_live。保留 tuned、budget 和神经分支复验。V5.4 没有把平地自动调参结果设为所有房间的默认解。
