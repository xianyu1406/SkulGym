# 通用智能体实验工具

本工具箱用来设计评测、核对事件回执、检查不同训练条件和验证小型规划器。示例完全离线，不启动任何游戏，也不会读写个人存档。

## 从这里开始

解压并进入这个目录，使用 Python 3.11 或更新版本执行以下命令。基础工具只需要标准库。安装了 NumPy 时会额外验证训练抽样、风险标签、移动反馈和缺失界限。独立的网页可以双击打开。

~~~powershell
python -B verify.py
python -B demo_transfer.py
~~~

[交互测试](预测与规划.html)提供两种可精确求解的情形。第一种检查预测历史结果的准确度与行动收益为何可能不同，第二种允许改变初始资源、已完成内容和期限，比较两个长期目标的最优首步。[公式与核验](模型与反例.md)注明了假设和不能外推的范围。全部是数学测试。

## 把自己的观测接进来

samples 目录提供可直接替换的格式样例。先复制到其他目录，不要把测试材料和自己的原始结果混放。以下命令只读取指定文件并输出 JSON。

| 想检查什么 | 运行命令 |
|---|---|
| 一条建议怎样成为真实动作 | `python -B lab.py events samples/events.jsonl` |
| 存档读回后是否达成计划状态 | `python -B lab.py goal samples/progress.json` |
| 不同实验集合是否共享身份或祖先 | `python -B lab.py partitions samples/partition.json` |
| 看一个不同种子却共享祖先的反例 | `python -B lab.py partitions samples/related.json` |
| 比较同起点两个版本的结局 | `python -B lab.py paired samples/games.csv baseline candidate` |
| 核对双方都到达和只有一方到达时的贡献 | `python -B lab.py required samples/stages.json candidate baseline` |

第四条命令应返回状态码 2 并报告 root 重叠。缺少可核验的根也会保留为 unknown。配对和到达比较统一用候选减基准。输入列由[字段与边界](接口与接入.md)说明。

## 哪些可以直接复用

| 组件 | 能核验的部分 | 需要新环境提供的部分 |
|---|---|---|
| decision_evidence、fieldkit.receipts | 建议、排程、动作起始、资源账目、未知回执 | 哪些字段是真实读回，动作单位与延后协议 |
| lineage_check、paired、coverage_core、attrition | 切分交叉、配对终态、组合出现和阶段到达 | 独立起点定义、目标、必经节点、初始身份 |
| motion_core、fieldkit.routes 与 progress | 输入方向与位移、单向失败记忆、已验证进度 | 采样周期、地图变动、资源消耗和有用进展 |
| training_order、horizon_masks、censored_score | 替换样本与重排、各时间窗标签、未知结果的可能影响 | 数据来源、事件单位、特征可见时间和掩码 |
| crossed_precision、precision | 交叉训练和验证样本的方差、配对二元结果功效 | 数据结构假设、希望检出的差值和真实算力 |
| transfer_core、finite_control | 合法性、资源限制、下一机会和有限步最优参考值 | 可读状态、有效动作、转移模型和实际反馈 |

通用部分不包含《小骨》游戏内容、头骨评分表或游戏专用预训练模型。历史程序曾用某些设置验证特定情形，不能把这些默认值直接视为其他任务的推荐参数。将真实环境接进来时，建议先记录而不出手，再验证动作与回执，最后独立测试策略是否改善真实目标。

[迁移实验模板](迁移实验模板.md)区分程序复用、重新训练、参数迁入与无适配泛化。此工具箱没有提供《以撒》或《哈迪斯》的实机成绩。
