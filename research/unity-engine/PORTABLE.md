# 跨游戏输入、时钟和状态核对

这个最小包只依赖 Python 标准库。可在新的游戏项目里复用。包内不含商业游戏文件、玩家存档、动作策略或学习权重。已验证的是输入和时钟审计方法，未在其他游戏上测量胜率或参数泛化。

## 本地验证

在解压目录运行以下命令。测试使用合成的边界条件和已公布的实测时间间隔。无需运行游戏、联网或使用 GPU。

```powershell
python -B -S -m unittest -q test_tick test_phase test_exchange
python -B -S phase_pack.py
```

除合成测试外，phase_pack.py 用 6 条外部时间序列、36 次独立启动的输入初值和原生回调记录复算 74,880 个受控输入的物理步数。预先记录的时间值只适用于离线重放。缺乏未来输入间隔时，不能把未来计时当成实时玩家可用的信息。

## 采集适配

每个游戏自行实现一个符合 tick_contract.Episode 的可迭代对象。先关闭一次测量，核对真实终态，再导出已经落盘的记录。

| 字段 | 定义 |
|---|---|
| identity | 元组，包含游戏版本、引擎、起点和合法存档标识、请求种子、输入协议及完整输入带摘要。同一对照下保持一致，另行记录待比较的干预 |
| start | 初始可见状态及资源限制。可以存放分域指纹。保留原始证据，不能把请求参数当作已生效状态 |
| terminal | 实际终止原因。预算结束、死亡、目标完成、受保护中止和加载失败应区分 |
| index | 从零开始的本次输入序号 |
| engine | 引擎真的采样到本次控制的逻辑时刻，不能用外部调用次数代替 |
| input_at | 实际绑定动作的引擎时刻。要从输入系统的回读取得 |
| requested / applied | 发出的按键位集与游戏收到的位集 |
| observed / required | 本次实际读取到的按键位和该协议约定的完整位集合 |
| physics | 这个输入间隔里真正发生的固定物理更新数。可以等于 0、1 或更多。未观察则留空 |
| seconds | 这一步实际前进的游戏时间。暂停可以为 0。未知则留空 |
| state | 声明的可观察投影。每个字段必须明确是动作之前还是之后，区别实际效果、策略预测和累计计数 |

输入位约定和采样点由本游戏定义。默认验证相邻的逻辑时刻连续，每个时刻一条输入。若控制器只在每 N 个时刻决策，仍需逐个记录游戏实际收到的保持动作。不要把重复按键折叠成一个逻辑时刻。受限观测应显式标明。未覆盖的字段和未知状态不能判为相同。不要为了通过比较先整理原游戏命中顺序或注入一份随机数结果。

### 读写和对照

在接入方将已完成的观测序列交给 trace_exchange.write，目标路径应不存在。

```python
from pathlib import Path
from trace_exchange import write, compare
write(reference_episode, Path("a.jsonl.gz"))
write(candidate_episode, Path("b.jsonl.gz"))
audit = compare("a.jsonl.gz", "b.jsonl.gz",
                ["@fixed", "@seconds", "hp", "position", "items"])
print(audit["matched_declared_projection"])
```

也可以直接运行文件检查和成对比较。

```powershell
python -B -S trace_exchange.py inspect a.jsonl.gz
python -B -S trace_exchange.py compare a.jsonl.gz b.jsonl.gz "@fixed" "@seconds" hp position items
```

@fixed 和 @seconds 是保留的验证通道。未采集时保留缺失。跨进程的对象编号通常不稳定。原始顺序和编号要保留，按事先解释的一对一标识映射进行的附加比较另列。删除尾行、改变按键、改写记录中间的字段或发生中途截断时，读取器会拒绝。摘要用于检查意外修改，不提供来源认证。返回的首次分歧采用输入序号。若状态在动作执行后记录，状态的边界序号为输入序号加一。

### 起始时钟的相容性

在计量周期固定且每次都为正的单一时间段，phase_gate.feasible 计算保持相同物理步数序列的初始时间余量范围。参数必须使用同一种时间单位。以下数字只是接口示意。

```powershell
python -B -S trace_exchange.py phase --period 0.02 --reference 0.002 --candidate 0.011 0.014 0.029 0.018
```

different 可作为否决条件，uncertain 需要补查，compatible 只能说明根据所声明的模型没有发现时间边界矛盾。若实际存在暂停、时间倍率改变、异步加载、帧长截断或捕获时钟开关，需对这些机制单独采样。尤其在切换捕获模式时，某一帧的标称时长可能仍为正，累计游戏时间却没有前进。原生回调记录才是检验依据。

## 在新环境重做的部分

1. 记录原版在相同种子、存档、输入和时钟下的自然重复差异。
2. 检查实际控制覆盖，选取对目标有意义的后续状态和事件。主机时长、引擎时间、物理次数和采样训练成本分别测量。
3. 将每个独立起点的全部重复作为一个统计单位。保留技术中断、自然失败、未进入的场景和缺失后缀。
4. 优化按单项开关对照。只在硬件、数据和可见性边界内声明结论。先检查游戏机制与资源安全，再评估吞吐收益。
5. 此包不负责启动游戏、控制桌面、创建进程副本、修改游戏文件或设置资源限制。子进程、存档隔离、监测和安全退出必须由接入方提供。Windows 上的工程保护实例见完整 SkulGym 仓库中的 resources.py、early_warning.py 和 engine_run.py。
