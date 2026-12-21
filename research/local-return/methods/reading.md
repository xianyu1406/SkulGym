# 相关工作与实验映射

这是问题和方法的出处记录，不能替代本项目的实机证据。以下工作没有给出本游戏上哪套控制器更优的结论。

| 问题 | 文献依据 | 在本项目中的检验 |
|---|---|---|
| 预测指标和任务回报是否同步 | Lambert 等研究模型学习目标与控制任务之间的偏离。[Objective Mismatch in Model-based Reinforcement Learning](https://proceedings.mlr.press/v120/lambert20a.html) | 在固定外层决策下只换权重，对比概率误差、可行动窗口和获胜差。这里估计局部危险，不假定拥有完整的状态转移模型 |
| 何时值得降低局部误差 | Farahmand、Barreto、Nikovski 把价值结构纳入模型估计。[Value-Aware Loss Function for Model-based Reinforcement Learning](https://proceedings.mlr.press/v54/farahmand17a.html) | 为后果严重和能改变决策的窗口单列指标。对照普通训练，避免把近端受伤代价叫作真实胜率价值 |
| 相同分数误差会不会改变行动 | Elmachtoub 与 Grigas 从后续优化代价评价预测。[Smart “Predict, then Optimize”](https://arxiv.org/abs/1710.08005) | 先查同一状态下阈值穿越和规划首跳的变化，再对比真实结果。不声称实现了原文的训练算法 |
| 何时概率不能按频率解释 | Guo 等分析分类概率校准。[On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html) | 同报 Brier 分数、对数损失、分箱命中率和介入区域的实际频率，校准只用开发数据 |
| 如何避免让价值权重掩盖预测偏差 | Voelcker 等讨论价值感知损失的校准局限。[Calibrated Value-Aware Model Learning with Probabilistic Environment Models](https://proceedings.mlr.press/v267/voelcker25a.html) | 分开给出加权损失和原始分布上的预测指标。加权后的输出不自动被当作真实事件概率 |
| 执行环境的偶然变化是否影响结论 | Henderson 等讨论深度强化学习的环境非确定性与复现困难。[Deep Reinforcement Learning that Matters](https://arxiv.org/abs/1709.06560) | 锁定同一模型和起点重跑，分别测输入、读取状态和终局差异，明确同机实机与跨主机差别 |
| 少量独立起点怎样报告 | Agarwal 等强调不确定性和稳健汇总。[Deep Reinforcement Learning at the Edge of the Statistical Precipice](https://arxiv.org/abs/2108.13264) | 配对起点为重采样单位。分别呈现输赢、失败、未到达。每帧不能算成一个独立游戏样本 |
| 环境多样性与泛化 | Cobbe 等使用过程生成环境检验泛化。[Leveraging Procedural Generation to Benchmark Reinforcement Learning](https://proceedings.mlr.press/v119/cobbe20a.html) | 按种子和进度来源隔离。新种子、未见条件、接口复用、重新训练和跨游戏权重迁移分别举证 |
| 旧策略收集的数据能否代表新轨迹 | Ross、Gordon、Bagnell 讨论序贯决策下的状态分布变化。[A Reduction of Imitation Learning and Structured Prediction to No-Regret Online Learning](https://proceedings.mlr.press/v15/ross11a.html) | 离线窗口只说明旧行为分布。任何可能改变路径的改动都要再跑自主实机，不能从原轨迹直接补写反事实胜负 |

后续若形成研究文章，先回答可证伪问题、分析对照与失败边界，再判断是否有独立贡献。架构比较、持续学习和目标游戏迁移不强行合并在这一研究里。
