# 第十一版 · 原版引擎与独立玩家分层复算

解压到独立目录。在含本说明的目录里使用带标准库的 Python 3.11 或更高版本。这里的程序不启动游戏，不依赖网络、额外模型、存档或图形设备。

```powershell
python -B -S -m unittest discover -q
python -B -S evidence_report.py report11.html
```

报告与同名来源摘要要求路径尚未使用。可以直接打开生成的 HTML 查看图表，浏览器不会读取其他文件。报告能在固定按键和真实玩家决策之间切换，还可以比较树人和勇者、持续运行和含启停、不同并发上限。点击条形可检查另一档的成本。报告按已测数据演算，不能替代本机启动前的实时资源核验。

## 每个问题的独立入口

```powershell
python -B -S era_contrast.py matched-results/engine-era-26.json
python -B -S cache_contrast.py matched-results/paired_tree_678_26.json matched-results/paired_hero_678_26.json
python -B -S native_capacity_export.py matched-results/cache_boundary27.json
python -B -S actor_scaling.py matched-results/actor-scale27.json
python -B -S actor_partition.py matched-results/actor-stages27.json matched-results/actor-scale27.json
python -B -S intervention_summary.py matched-results/branch-effects27.json
python -B -S query_pairs.py matched-results/lookup-pairs27.json
python -B -S equivalent_visits.py matched-results/approach27.json
python -B -S campaign_ledger.py matched-results/campaigns27.json
python -B -S objective_history.py matched-results/boss-proof27.json matched-results/campaigns27.json
python -B -S rejected_checkpoint.py matched-results/castle-rejected27.json
python -B -S store_funnel.py matched-results/store-ledger27.json
python -B -S shelf_bound.py matched-results/stock-exposure27.json
```

- 引擎部分保留原版逻辑帧和每帧输入。相同场景使用同样按键，关闭玩家推理。给每个进程分配一个 Unity 作业线程，多路按共享三级缓存的处理器组分配。九路是独立压力复验，不能用它替换八路对照中的原始参照。配对数据与持续测速数据有重叠，不相加。
- 自主决策部分中，每个进程运行完整决策程序、模型和原版游戏。用每批首尾时钟区间而非进程帧速相加计算并行吞吐。统计同一投影下的动作、物理步、可观测战斗帧数、运行重叠、每万帧 CPU 时间和进程私有内存。帧间隔最慢的 1% 在每批内选择，含临界并列。读取、规划、记录开销均为墙钟内的阶段时间。不同任务不能直接相减计算某个模块的贡献。
- 动作干预部分使用已知受击位置固定后续按键，先核对干预前状态再考察有效冲刺、实际承伤和输出。它回答特定事件在一条观察路径上的局部问题。实时决策拿不到未来受击时间。
- 跨局部分把游戏胜利和目标达成分开。每项由原机独立进程重读存档并核对。公开部分只验证统计与连续字段，不能在另一台机器上替代原始读档。每个存档只有一条有联系的成长路径。国王战阵亡后返回城堡时的可用科技与重开读数不同，作为一份失败记录单列在 castle-rejected27.json。
- 商店部分核对两局相连的魔镜成长记录，另含一个零商店片段。同一店中的重复选择存在依赖。只算实际发生的付费，不从未选中的报价推断实际收益。没有观察到的物件保留未知。

## 跨游戏复用边界

首先复用计时分母、资源观测、回执关联、输入前缀核对和跨局证据结构。不同游戏需重新实现原生状态、可用动作、交互收据和存档读回适配。动作空间、策略参数和统计阈值都未获得跨游戏验证。更早版本的说明和数据保留用于复算旧条件。第十版旧并发结论适用于当时的系统调度。
