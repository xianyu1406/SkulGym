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

## 第二版增加的常驻进程与变步长核验

每次重置都要记录三类采样。进程真实时间、游戏托管的时间、控制器使用的时间可能采用不同起点。还要独立记录引擎非缩放时间。跨局存活的记录若仍使用旧时间戳，虚拟时钟回退可能影响交互冷却、双击和等待中的协程。不要更改策略中的阈值来掩盖这个问题。

以下检查也只用 Python 标准库。epoch_digest.py 会读取 8 个实机进程的 24 段匿名入口计数，复算不同计时条件的结果。

```powershell
python -B -S -m unittest -q test_session test_periods
python -B -S epoch_digest.py
```

### 检查跨局读数

对每个时钟域建立独立的 Window 序列。前两个参数为该计时域的原始起止读数，后两个为实际提供给调用者的虚拟起止读数。只有在区间之间应按真实时长推进时才使用这个检查。若原始来源换了进程、重新计时或暂停方式不同，必须先明确新的边界语义。

```python
from session_contract import Window, boundaries

before = Window(5, 12, 5, 110)
bad = Window(13, 20, 13, 118)
good = Window(13, 20, 111, 216)
assert next(boundaries([before, bad]))["backwards"]
assert next(boundaries([before, good]))["continuous"]
```

### 别把清除输入历史误当作丢键

对于会清空历史且在下一次提交后把历史设为新值的输入库，记录每个键的按住、按下、松开、采样位、重复更新、提交前清理标志、提交前当前位和提交后历史位。独立保留相邻掩码模型的差异与直接读到的原生历史证据。没有清空标志时返回历史不可确认，不能根据刚关闭的界面倒推存在清空。没有验证目标输入系统的语义前，不适用这一清空模型。

```python
from session_contract import Buttons, audit_buttons

tick = Buttons(0, desired=2, held=2, down=0, up=0, sampled=3,
               cleared=3, before=0, last=2)
result = audit_buttons([tick], required=3, initial=1)
assert not result["adjacent_ok"]
assert result["native_history_ok"]
```

### 检查变化的物理周期

clock_accounting.schedule 逐一读取区间的缩放增量和实际生效的固定周期，从首次游戏时钟减去物理时钟的余额开始，返回本区间可解释的物理步数和剩余时间。必须保留真实回调数作独立对照。高精度时间、观察时刻、周期更新位置、最大步数限制和重置都要在目标引擎上确认。

```python
from clock_accounting import schedule

steps = list(schedule(.007, [.016, 0., .005, .016], [.016, 10., .005, .016]))
assert [v.callbacks for v in steps] == [1, 0, 2, 1]
```

这些函数只复算观测数据，不写入引擎。一个游戏上通过的输入语义、采样频率和时钟阈值不能当作另一个游戏的默认值。

## 第三版增加的多进程计量

同一台机器、同一组进程使用同一单调时钟。每个采样段记录所在通道、从零开始的段编号、实际控制窗口、确认的输入次数、任务认可的有效观察、固定回调数、引擎时间增量和原生终止。接入方必须分别验证这些字段的采集方法。有效观察缺失、物理未知或引擎时间不可靠时传 None，不得填成零。

```python
from sampling_contract import Interval, aggregate

a = Interval(1, 0, 0, 4, 400, 130, 440, 6.0, "budget")
b = Interval(2, 0, 2, 5, 290, 118, 300, 4.8, "death")
result = aggregate([a, b], expected_lanes=2, outer_duration=8)
assert result["control_rate"] == 138
assert result["overlap"] == 0.4
```

两路共同经历 5 秒，并非 7 秒。合计速率用所有完成的输入除以共同墙钟跨度，保留窗口间空档和不同时结束的时间。计入启动、退出等外部开销时再传 outer_duration。不同机器上互不相干的绝对时间不能直接用于这个接口。

异步轮询的检查需要实际观测到原生请求的未完成次数、基础节奏是否需要等待、是否执行限速策略与实际支付的额外时间。必须按照读取结果在前、调节下一个真实更新在后的因果次序处理。多个请求不能重复累计同一个等待，无法直接观察的条件返回未知。

```python
from sampling_contract import PollFrame, check_pacing

p = [PollFrame(0, 3, False, False, 0),
     PollFrame(1, 0, False, True, 0.01)]
assert check_pacing(p, enabled=True)["extra_ticks"] == 1
```

实机汇总样例只保留相对时间、计数、终止类型和对照结果。使用以下命令可从 4 个独立工作组、12 个自主片段重新核对 280,378 个输入的吞吐分母。该示例没有存档、策略权重、用户按键或原游戏资产，无法用于重放游戏。

```powershell
python -B -S -m unittest -q test_sampling_contract
python -B -S sampling_contract.py
```

跨任务迁移应重新定义有效观察。以动作游戏中的可操作战斗为例，等待资源、角色被锁、过场和游戏提示可能仍在消耗真实输入。对别的任务，可以改用有明确观测证据的目标状态，始终保留总输入、未达标和缺失区间。

## 第四版新增的时间精度和单动作检查

下面两个接口只做核验。它们不会启动游戏、修改存档或向运行中的客户端发出指令。示例使用合成数据。运行单元测试可以检查时间缺失、先后顺序、浮点精度、回退、按钮冲突和不一致的观测窗口。

```powershell
python -B -S -m unittest -q test_press_contract test_action_contract
```

### 真实按下时间

```python
from press_contract import Press, audit

events = [Press(0, 4, 1.0, False), Press(30, 4, 1.5, False)]
report = audit(events, threshold=0.5, precision="binary32", inclusive=False,
               origin=1.0, frequency=60)
assert report["complete"] and report["counts"]["flag_mismatch"] == 0
```

Press 记录实际采样序号、按键标识、输入库保存的时间和双击标志。两个时间单位必须相同。每个按键只在发生按下时提交。历史确实清除时，给这次按下提供 reset=True。没有直接观测的时间或标志用 None。不能用外层请求时间代替原生读表。先确认本游戏的阈值、是否含等号和精度。未配对的首按不用于判断。时间倒退单独计数，不能判作正常的快速连按。

只有验证了固定频率及初始单精度读数才传 origin 和 frequency，其他情况均省略。这两个参数仅提供舍入敏感性分析。complete 只说明所有存在前驱的按下都有可比较的时间差与标志，分类错误仍需另查 flag_mismatch。

### 去掉一次按住

```python
from action_contract import omit_one_hold, Agreement, evidence

v, stop = omit_one_hold([0, 6, 5, 1, 4], index=1, button=4, allowed=7)
assert v == (0, 2, 1, 1, 4) and stop == 3
whole = Agreement(5, 5)
before = Agreement(2, 1)
proof = evidence(position=1, horizon=4, originals=[whole, whole],
                 changed=[before, before], repeat_changed=whole,
                 readback=True, safe=True)
assert proof["eligible"]
```

原始带至少要包含目标按键前一个时刻。button 是单个按键位，allowed 是合法位的掩码。特定游戏对组合键的额外限制由适配器验证。只从按下的起始位置到第一次松开前移除这一位。

Agreement 的两个整数都是从第零个时刻开始连续验证相同的长度，依次对应产生动作前与执行动作后。未观测处必须截断，不能假设一致。干预位置为 i 时，至少验证至第 i 个动作之前和第 i−1 个动作之后。执行两个原始带、两个修改带，每个都要与自主来源核对。还要单独比较两次修改带。检查相同结局窗口时，原始重复和修改重复在各自方案内都要一致，允许不同方案在干预后产生不同结果。readback 和 safe 须由独立按键回读与资源监督证明。通过只说明这些观测范围内可以作局部比较，不能证明内部状态完整复制或策略在别的游戏有效。

## 第五版附带三组真实汇总的标准库示例

```powershell
python -B -S work_example.py
python -B -S candidate_example.py
python -B -S window_example.py
python -B -S -m unittest discover -q
```

第一项比较实际观察长度与同一控制预算。第二项按六个起点重算工程参考、封存旧程序和候选的吞吐。第三项用单次防御干预产生的累计差，展示改变结果窗口如何改变对后续效果的判断。原始输入、状态、归因证据与商用游戏均未打包，只能复核已经导出的汇总运算。

action-windows.json 每条序列使用四列。第一列是发生差值改变时距离动作的控制次数，从 1 开始。另三列依次是保留动作少受的伤害、剩余生命变化差和累计进度输出变化差。第二列以后正值表示对保留动作有利。两个改变时刻之间沿用已经实测且保持不变的差值。筛选 12 个入口后共 5 个有合格动作，仅 3 个通过全部重复和前缀检查。多个窗口来自同一次干预，不能当成不同样本。

## 第六版新增长按触发、并行墙钟和有效吞吐

```powershell
python -B -S repeat_example.py
python -B -S cohort_example.py
python -B -S -m unittest discover -q
```

### 从截止时刻判断长按

repeat_contract.HeldClock 用于首次按下后按固定时间等待，触发后从本次读数重新计时的输入系统。必须先确认游戏采用这个机制。若游戏按累计次数补发、反复累加到上一个截止时刻、由操作系统决定或存在不同速率的多组按键，需要在适配器中分别处理。不能把该包内的时长当作普适按键参数。

```python
from repeat_contract import HeldClock

clock = HeldClock(keys=2, first=0.5, interval=0.25,
                  precision="binary32", inclusive=True)
clock.step(2.0, previous=0, held=1, observed=0)
result = clock.step(2.5, previous=1, held=1, observed=1)
assert result.equal == 1 and result.discrepancy == 0
```

每次提交应有同一时钟域中的实际读数。previous 是经过底层清除后参与本次判断的前一状态，held 与 observed 分别为这次按住和原生重复触发标志。输入是各键的位掩码。若片段从按住中途开始，未知历史位记录在 unknown。不要把未知当成验证成功。uniform_clock 只用于已经确认频率、起点和时间语义的进程片段，不能覆盖原生读数。每段开始时分别创建检查器。

hold-intervals.json 含 129 个至少 40 次控制的匿名连续按住区间，仅给出两种计时域的相对起点秒数、片段内起始控制序号、持续长度、实际标记相对于按下的偏移。没有键名、按键组合或游戏状态。验算结果按键次统计。多个来自同一进程的区间不能作为独立进程。计时边界随读数精度、起点和比较符号变化。原生标志出现不等于角色一定有动作。

### 计算多个进程共同交付的工作

cohort_contract.combine 接收每段的进程号、第一条真实控制与最后回复的单调时钟读数、已完成的工作量、其中符合预定可用定义的数量、实际终止原因。时间必须在同一个可比较的时钟域中。inclusive 计入整个客户端生命周期，dispatch 再包含本次准入等待与启动器开销。提前结束时只算实际覆盖。若缺失整个实例、同一路区间重叠或三段时间不相容，拒绝计算。

```python
from cohort_contract import Segment, combine

rows = [Segment(1, 0., 10., 900, 180, "budget"),
        Segment(2, 1., 5., 200, 100, "early")]
r = combine(rows, inclusive=15., dispatch=20., expected_width=2)
assert r["control_hz"] == 110. and r["overlap"] == 0.4
```

parallel-work.json 的工作组依次记录类别、逐路相对首条输入的起止时刻与控制和有效样本数量及终止原因、含启停时长、含本轮准入和启动器的时长、并行数。时间单位是秒。只读已完成的实机工作组，准入被拒而没有进程的请求另计。自主轨迹要有地图、处于战斗、可行动且有敌人，固定输入的有效样本指标留空，文件中的数量占位为零。跨组对照对各次测量的速率取几何平均。分母为零时不报告倍率。每一类的单路都是本类对照，不把不同测试条件的倍率连乘。

## 第七版的连续工作分解

```powershell
python -B -S queue_example.py
python -B -S -m unittest -q test_queue_example
```

游戏进程可能在不同时间结束。一个方案每秒给出更多有用观察，可能因为有效样本占全部输入的比例变大，也可能因为单条活动路径获得更多控制，或者不同路径的工作时间重叠得更充分。用以下等式逐项核算。

**每秒有效观察 = 有效观察占比 × 每个活动进程秒的控制数 × 平均活动进程数**

假设共有 U 个符合要求的观察、N 个完成控制，各个客户端活动秒数之和为 B，分配完整耗时为 T。三个因子依次为 U/N、N/B、B/T。若两个进程同时控制一秒，B 增加两秒而 T 只增加一秒。活动时间之外的准入、等待、冷启动、重置和停止成本应留在 T 中。分配起止时钟须是同一主机的单调计时，或经过独立核验的共同时基。已经结束的轨迹不能用剩余预算填补。

queue-intervals.json 提供去除绝对时间、种子、键位和角色状态的工作区间。每行依次为物理路径编号、相对于本组第一次控制的开始秒与停止秒、完成控制数、有效观察数、真实终止原因。每个完整组有两条物理路径，每条先后执行三个独立客户端。split 单独保留被中断的组。该组每行只含分配编号、实际控制、有效观察、终止情况，不给缺失的共同耗时补数。

- group 等上一轮全数退出且本轮全部就绪。
- immediate 等上一轮全数退出，各自就绪后先行。
- independent 每路只等待自己的上个进程完全退出和新的资源批准。每路仍有相同份额。

每种条件都只对完整且分配相等的工作组比较。运行顺序预先固定，第四个工作组触发技术中断。三种方式一起比较时只能使用首轮。独立接续与两次都等齐的比较，只有在第二轮两组也完整交付后才另外给出两轮结果。分别求各个因子的几何均数及其比值，在分母不为零时复核三个比值相乘与实测速率比一致。该等式是记账关系，单个因子变化不能证明因果机制。每个进程经历的战斗、提前死亡和资源负载可能相互影响。未执行的工作、保护中断和未通过的比较须另列，不能凭成功片段估计正式胜率。
