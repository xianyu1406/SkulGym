# SkulGym V5.1 · 两名近战敌人间的主动选敌

[完整实验报告](docs/V5.1.md) · [逐帧回放](reports-v5.1/results/replay.html) · [全部成绩和配对表](reports-v5.1/results/RESULTS.md) · [运行与复算指南](docs/V5.1-RUN.md)

双击 View-V51.cmd 离线查看真机和模拟器的高层选择。每个决策窗包含两名敌人的得分、当前锁定、换序前后底层会发出的按键，以及实际命中事件。蓝色的模拟干预按钮可以查看同一状态下保持和切换的后续结果。

![主动选敌实验](reports-v5.1/results/overview.png)

V5.1 在原 V5 稳定实体槽和每 4 帧决策的基础上增加共享打分网络，未重训底层。历史项目文件维持原名与内容。旧版入口见 [V5.0](START-V5.md)。
