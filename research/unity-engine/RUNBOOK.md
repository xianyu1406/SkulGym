# 隔离工程环境使用说明

## 先确定要复算什么

第一组工具只读仓库里的测量数据，不启动游戏，也不需要登录 Steam 或连接 GPU。第二组工具运行本机私有副本。仅在同一已适配版本上复现。模型文件和商业游戏文件分别校验，新建目录必须独立于游戏安装、存档目录和仓库自身。

| 任务 | 入口 | 需要实机 |
|---|---|---|
| 复核聚合统计、时间、输入契约、异常案例 | lab.py verify | 否 |
| 从已发布的时间间隔和初始时钟重算物理步数 | phase_pack.py | 否 |
| 验证已有实机轨迹 | lab.py report、lab.py compare | 需要本地记录，不启动 |
| 检查进程、原生计数器和容量上限 | resources.py、lab.py capacity | 需要本机 Windows 计数器 |
| 从已验证的安装构造新副本 | prepare_lab.py | 需要已安装的受支持程序 |
| 编译局部工程观测程序 | lab.py build | 需要隔离副本与编译器 |
| 通过固定输入或自主控制比较选项 | lab.py run | 是 |

## 本机复算

在 research/unity-engine 目录打开 PowerShell。建议 Python 3.13、NumPy 和 psutil。以下环境变量仅对当前进程及其子进程生效。保持相邻的 research/local-return 目录完整。

```powershell
$env:PYTHONUTF8 = "1"
$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
python -B lab.py verify
```

不需要执行任何优化器或回合时，可直接运行 python -B phase_pack.py，仅读物理步记录。完整核验包含临时随机张量的小规模 CPU 单元测试。所有输入数组都是人工构造的，验证后临时目录释放。历史商业程序和存档不会随这个仓库分发。

## 建立自己的新副本

只用于合法、版本相符的 Windows 安装。仓库中的 expected_game.json 只列出本次核对过的版本文件与指纹。若不符，应作为新平台重新建立参考版本。不要忽略拒绝条件，也不要手工替换原安装或进度文件。将下面三个路径替换为自己的位置。工作区和证据目录都要使用尚不存在的新路径。

```powershell
$env:SKUL_HOME = "D:\SteamLibrary\steamapps\common\Skul"
$env:SKUL_LAB = "D:\SkulExperiments"
$env:SKUL_EVIDENCE = "E:\SkulMeasurements"
python -B prepare_lab.py new --work $env:SKUL_LAB --evidence $env:SKUL_EVIDENCE --installation $env:SKUL_HOME
$env:TEMP = Join-Path $env:SKUL_LAB "temp"
$env:TMP = $env:TEMP
python -B lab.py capacity
python -B lab.py build evaluation01
```

若手头已有本地封存的原控制器 DLL，可以在创建时额外给出 --binary 和文件路径。完整重编译可能得到不同的程序集标识。应保留新构建的独立清单。不要混用不同控制器的原始计量。

## 在固定输入上检查一次候选版本

Steam 应由用户本人登录。保持用户正在使用的游戏进程关闭，程序会检查这一点。桥只在新建副本放入本次使用的 DLL。游戏按无图形、低于正常优先级、后台运行。接收的每个输入都必须给出完整的绑定和回读。进程内存和机器的提交余量分别看待。

```powershell
python -B lab.py run source01 --build evaluation01 --profile baseline --case tree --frames 2400
python -B lab.py run fixed01 --build evaluation01 --profile baseline --case tree --frames 2400 --from-run source01
python -B lab.py run fast01 --build evaluation01 --profile measured --case tree --frames 2400 --from-run source01
python -B lab.py compare fixed01 fast01
```

命令使用不同的结果名称，旧结果不会被覆盖。第一条由冻结策略决定动作，后两条从第一条读取输入。在开放环重放中，即使策略有新的建议，游戏仍按输入文件执行。游戏提前结束时，以实际控制长度计，短缺后缀需要单列。一次成功比较不能验证其他地图、事件和长期表现。

| 环境名 | 作用 |
|---|---|
| baseline | 使用原有桥的时钟和默认作业队列，保留完整仪表 |
| measured | 使用预先选定的单实例速度候选，仍保留原有局内时钟 |
| timing | 独立研究虚拟时钟和异步过渡节奏，需另与接近实时的输入带核对 |

三个环境的开关均可在 research-profile.json 查看。它们是工程配置。原版游戏、真实输入和现有训练桥各自的时间语义需要区别。不能把未经验证的配置直接用于正式训练、胜率评测或个人进度。使用 timing 时请保留交互等待、暂停输入数、物理计数和加载路径。原生存档接口只用于实验自己创建的私有空白槽及其派生复制件。

## 停止与故障

在当前 SKUL_LAB 或 SKUL_EVIDENCE 的根目录创建普通文件 STOP，将阻止新的准入并请求当前任务在下一次可用边界退出。进程结束后查看本次 safety.json、各槽 exit.json 和完整成本清单。发现保护触发后先核对实际资源，保留失败现场。reconcile.py 只接受有证据表明在首个受控输入前中断的分配。没有通用自动重试。

常规单实例使用预留启动峰值。受限短回放必须有另外的本机构建证据和预检，不能以短片段的内存推断完整游戏所需容量。多路、常驻重置、变速与新版本都要重新测量。无需扩大分页文件或改变系统设置。

## 转移到其他 Unity 游戏

从 tick_contract.py 选择开始条件和引擎回调。先记录按键所有位的真实回读、每次输入覆盖的物理步数、引擎缩放时间、不可缩放时间、可辨识对象和所有终止原因。再建立本地输入带、只读采集、时钟域划分和出口核对。phase_gate.py 的输入是固定周期、首次采样余量和独立的外部时间带，不能从未知的未来自行推断。变化的物理周期、暂停和场景切换应作为新的实验条件。

更换游戏时，替换应用生命周期、读档和输入实现。保留聚合口径、风险边界、对照方法和失败记录。代码复用与训练好的玩家权重迁移是两种不同结果。

## 独立分段采样和热重置诊断

这条入口只适用于已经按前文准备好的隔离目录。新构建使用既有冻结控制器。它只修改实验副本中已经列出的位置如何读取虚拟时间，并加上输入系统的只读核验。不会将新参数写回行为模型、真实存档或历史训练任务。

```powershell
python -B lab.py capacity
python -B lab.py build-service runtime01
python -B lab.py sample sample01 --build runtime01 --case castle --frames 24000 --episodes 2 --pacing load
python -B lab.py sample-report sample01
```

每个标签和构建名只使用一次，sample-report 可以反复运行，不会再次启动客户端。多段采样默认使用独立进程，各段在控制上限或原生终止时先收尾，检查原生游戏日志和资源，然后单独进行下一段准入。若有未确认的退出或严重异常，保留未开始的分配，不自动尝试替代样本。castle 和 mirror 分别为已登记的普通和魔镜 10 测试入口。每段的 frames 参数是上限，原生提前终止立即保存。按需要变更为已有的其他工程起点。执行时仍然计量原生物理和逐个按键。若任务仅要求以既有日志复查，用 sample-report 即可。

- 实时时钟在进程内延续，游戏托管读表和控制器读表各自继承已完成区间的时间差。非缩放时间单独使用原生非缩放时钟作为来源。系统与进程监测不使用这些时钟。
- load 在原生加载协程有待处理工作时限制到约 60 Hz。map 只在当前地图不可用时限速，供异步加载的工程对照。两种都不丢弃空闲时刻、物理回调或引擎事件。不要取消回调和原生清理来改善跑分。
- 输出报告同时列出原始按键边沿差异和受检输入库在提交前清除历史的证据。未观察到的标记不能事后补填。检查报告中的 sampling_issues、重置字段、输入确认、实际到达房间和退出原因。监测正常不能说明可见世界等价，提前死亡也不会被自动替补。
- --boundary fresh 是默认分段方式。--boundary reuse 保留同进程热重置，仅用于复核跨段问题。曾观察到对话打开时重置可在后续段触发文字协程越界。每段独立启动有额外开销，后续段不继承旧进程中的游戏对象。
- 此入口默认单客户端。不得将受限短输入回放获得的双路资格用于长会话。保留实例和累计的页面提交、磁盘、GPU、物理内存、启动余量和长期趋势检查。不会批量启动正式胜率任务。
- 想复查跨局等待的干预数据，可以离线运行 python -B -S epoch_digest.py。可迁移的输入与时间核算见 [PORTABLE.md](PORTABLE.md)。

## 观测异步资源请求的实验版本

旧的地图条件不能覆盖已经处在房间内、等待掉落资源加载的时间。这个实验版本只在原有协程读到资源尚未就绪后，限制下一次更新的外部节奏。每个输入最多多等待一次。它保留原始完成位、物理计算、回调和玩家的决定。请求日志只能证明调用方读取了未完成信号，不能证明所有资源加载都在观测范围。

运行前先按照本文准备新副本，保持用户客户端关闭，确认容量检查至少允许一个客户端。构建和实机入口均不覆盖已有输出。对演示中的构建名称和任务名称使用新的独立标签。

```powershell
python -B lab.py capacity
python -B lab.py build-service wait01 --requests
python -B lab.py sample sample02 --build wait01 --case mirror --frames 24000 --episodes 2 --pacing required
python -B lab.py sample-report sample02
```

在相同构建中将 --pacing 换成 map 可保留旁路记录，只按地图状态限速。required 还会考虑刚刚实际收到的资源未就绪信号。只有私有候选使用这一机制，不覆盖基准策略。若选择 required 但程序集没有观察功能，采样前就会拒绝。这个版本要求当前受检的 Windows、Unity 和本地游戏资源，不能仅凭编译成功就部署到其他版本。

先分别核对报告中的输入、时钟回退、历史清理、查询和资源预留。当记录显示真实控制已进入游戏，仍需确认可交互目标是否存在、动作有没有产生预期后果、是否到达目标场景。时钟窗口外的读数和未观测状态保持未知。带非缩放时间记录的 delta_contrast 仅用于离线固定按键诊断，不包含在此自主采样入口中。

## 新的独立诊断

下面的命令默认都不加入正式玩家。只在已有对应证据的隔离工作区中复核，用新输出名称。已有的控制器、旧任务和记录不能覆盖。

| 问题 | 入口 | 核验范围 |
|---|---|---|
| 频繁复位是否比常驻可靠 | rotation_capacity.py、session_health.py、exception_context.py | 按进程统计启动、回读、无进展段和原生日志。后续加载记录只证明同一客户端还有进展 |
| 长片段时间去哪里了 | long_profile.py | 将控制器内、外和输入间隙按每个客户端的实际时间核算。子阶段与慢帧的分组会重叠 |
| 浮点舍入会否改变双击分类 | precision_review.py、press_witness.py | 先复算已关闭的片段，另在独立版本只读每次按下的原生时间戳。不改写输入，不覆盖旧的警报 |
| 两项对象查询能否再组合 | split_query.py、split_review.py、verify_queries.py | 对象池与场景树在不同的调用点直接对照 Unity 原生实现。首轮全部返回原查询，不可相互作参照 |
| 脚本、物理与其他阶段的剩余开销 | loop_budget.py | 观察现有顺序不变的 PlayerLoop。额外标记本身会耗时，主循环和控制器计量有重叠 |

查询的组合研究使用另一个独立程序集。旧程序仍拒绝未经区分的第二查询路径。先用 split_query.py 的 build 和 shadow 生成用于对照的独立构建及登记，按本机资源资格运行有限的 suite.py 清单。split_review.py 在全部七次原生核对、输入和资源检查通过时才给出下一次工程测速许可。measure 还需要已有独立输入带与该登记结果。单次抽查不能证明其他时刻的对象集合完全一致。不能把有直接使用的次数算进与原实现相等的次数。

这些测量脚本均不构成游戏安装包。分支、临时优化器、时间诊断和人工输入带都只用于研究。纯标准库可移植部分的入口见 [PORTABLE.md](PORTABLE.md)。

## 速度、停顿和动作作用

plan_cost.py 对单独的控制器源码副本插入调用计时，保留每个被测方法原来的参数与表达式。外层调用时间包含子调用，扣除已计时子调用后才可以比较各自占比。变更方法布局可能影响编译器和垃圾回收行为。stall_census.py 独立统计未插入这些计时器的历史片段，核对策略主体停顿与网络调用、同一时间窗的回收计数。不能从两个事件重合推断因果。

dash_study.py 预登记新的独立研究起点。reserve 接受本地已有研究排除的种子集合，生成不重复的新私有条件，原始行为策略不变。首先记录冻结控制器的真实行动，再用 replay 在独立文件中构造两种逐帧按键。只有首次合格的防御冲刺连续按住期间有一位差异。没有出现合格动作的起点不能替换。dash_effect.py 将同一动作的重复、完整可见状态、物理、随机状态、真实输入回读和末端时间窗分开审查。该分析在离线重放后筛查相同起点，不能将结果解释为可在线分支、改变神经网络的效果或胜率。

上述测量都保留源代码版本和输入区域的独立性。原始样本、种子分配、游戏文件、存档和模型权重仅保存在研究者的本机。

## 可选的输入库原生读表

```powershell
python -B lab.py build-service observed01 --requests --native-press
python -B lab.py sample keycheck01 --build observed01 --case castle --frames 6000 --episodes 2 --pacing required --boundary fresh
python -B lab.py sample-report keycheck01
```

额外读取每个按键最近一次按下时保存的单精度时间。诊断构建每个控制多写 18 个双精度字段，共 144 字节。显示的 timers 保留先用单精度除法再相加的旧计算结果。press_timing 对同一片段内有直接读数的按键配对，分别报告原生标记和两种舍入次序。读数缺失、时间倒退、原生分类不符或证据不全不能用一条拟合曲线消除。没有这个观测器的历史样本保持原先判定。跨段时钟和输入清除仍使用各自的独立检查。

## 分开检查估值和写出

第一组用 predicate_trial.py 和 predicate_review.py。只在一次历史报价中缓存完全相同的两段字符串判定。审计模式下每次命中仍按原法计算，玩家收到原值。paired 模式同一请求各算两次，交错先后顺序，比较全部分数字节、上下文计数、说明和随机状态。未通过前置检查时不能使用只读缓存的路径测速。

第二组用 journal_trial.py 和 journal_review.py。对照每次调用原来的文件追加。另一条路径仅在同一进程和同一段内维持打开的私有文件，每条记录都先写出并完整刷新，再交还控制权。校验时在独立副本另写一份，按帧号和字节数检查每一行，对最终文件做完整比较。不得用于会由多个进程同时写入的日志。合并后的交错对照保留关闭全部、只用第一项、只用第二项和同时启用四种条件。

以上开关属于隔离研究，默认不写入正式控制器。没有修改关键词语义、装备价值计算、搜索宽度、胜率评测参数或系统环境。

## 只在本地重算自主战斗观察

```powershell
python -B -S work_example.py
python -B -S -m unittest test_work_example
```

data/work-sample.json 仅含分组、实际输入量、满足战斗条件的观察数、耗时和到达时间边界。每一行有两个相同入口的重复。在原始长度、同起点共同批次、全部样本共同批次三种条件下重算。六个起点共有 46,656 种有放回有序重抽样。程序按相同计数的组合并加权，避免有限随机抽样时对存储顺序的依赖。可用观察数为零时不填充伪计数。公开的聚合数据不能验证某个存档内容、每一个原生回调或对照是否改善最终任务。

## 在自己的隔离副本里复核装备池估值与交易写出

```powershell
python -B lab.py build-appraisal prices01
python -B lab.py appraisal logcheck01 --build prices01 --case castle --frames 24000 --variant check
python -B lab.py appraisal-report logcheck01
```

这是一个独立的单客户端研究接口。每次只有一段，必须使用未占用的新名称。五个 variant 均保留相同的原生游戏、控制器、资源观察和回读。original 保留原判定与逐次文件追加。check 把原始文本另写到一份立即刷新的镜像并比较字节。text 只复用本次报价内完全相同的布尔判断。file 只复用打开的日志文件。both 启用后二者。每个设置仍保留测量成本。只有触发实际报价或写出事件时，相应检查才有样本。新平台应先核对原始程序、查询和记录，按前节分别验证判定、分数和写出一致性。实验设置不会写回正式程序，不能直接作为跨游戏或任意存档的训练资格。

所有接口须在正版安装的相容私有副本中执行，遵循当前可用资源准入。任何阶段的压力或原生异常不得用另一个名称重跑后覆盖。

### 独立启动一段更长的普通模式或魔镜 10 研究运行

```powershell
python -B lab.py capacity
python -B lab.py build-appraisal market01
python -B lab.py appraisal journey01 --build market01 --case castle --frames 288000 --variant both --long-window
python -B lab.py appraisal-report journey01
```

这对应普通满天赋、空钱包的私有工程城堡条件。已有合格的构建可以直接使用，不重复创建同名目录。把 case 参数换为 mirror 对应魔镜 10 满天赋工程入口。使用新标签记录每次启动。这里是无图形客户端，无法观看画面。不会写回个人进度。这个入口不改变默认的较短片段上限，需要显式传入 --long-window，限定为单进程、单段、最多 288,000 个真实控制，按游戏终止或保护事件提前结束。默认保留单实例要求、启动前准入和运行中资源保护。

appraisal-report 只重新读已结束的记录。普通入口核对实际终点接口、普通完成标志及按键与回调，另列原生异常。魔镜 10 的观察还核对完成等级和累计通关次数。它们不是独立的全世界状态校验。遇到未完成、证据冲突或失败时保留原文件，不能把达到预算当作通关。

实际样本与临时优化器的测量使用另一套有限的试验入口，在内存中独立更新和数值复算，受测玩家不接收这些更新。本页的 appraisal 命令不执行神经网络训练。
