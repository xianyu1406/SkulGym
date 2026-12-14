# SkulGym 第一章实验与复算

本轮工程为增量。在一个新文件夹解压原始 `SkulGym-0.5.6-experiment.zip`，随后解压同批次的 Delta 包。两个压缩包的 SkulGym 成员应无重名。进入合并后的 SkulGym 文件夹操作。原件 SHA256 为 `66256375394e596dadfdaaba311d2f363901c03e2ac120b5c91964f6bf569b17`。报告放在 SkulGym 文件夹旁，正文与曲线均可离线查看。证据链接依赖解压目录。

## 离线检查

实测 Windows 64 位、Python 3.13、NumPy 2、PyTorch CUDA 和 Node.js。完整工程沿用 uv.lock，首次使用时用 uv sync --frozen 准备本地依赖。复算只读取原始记录，不会启动游戏、自动下载存档或重训模型。当前工作区已安装依赖，可用以下命令复算。

```powershell
.\Reproduce-Chapter1.ps1
.\Reproduce-Chapter1.ps1 -Section policy -Batch dev01,gate01
.\Reproduce-Chapter1.ps1 -Section receipts -Batch gate01
.\Reproduce-Chapter1.ps1 -Section history
.\Reproduce-Chapter1.ps1 -Section tests
.\Reproduce-Chapter1.ps1 -Section viewers
```

可传入 `-Python` 和既有环境的解释器路径。policy 从每批冻结源码与原始观测核对目标、动作、所有帧的按键和事件、结束状态。history 重验 11,386 个基线文件并重算旧版 38 个错记帧。receipts 从原始角色事件、波次及过门记录独立计分。viewers 用 Node 脚本验证回放读取、定位和交互，未作像素级对照。工程中的回归单测若需运行 Rust 后端，应先按历史版本入口准备原生库。

独立复核压缩包无需本地游戏或第三方库。按包内 README.md 操作。不要禁用 Python 断言。

## 本版目录

|入口|用途|
|---|---|
|STATUS.md 和 reports-ch1/progress.json|当前阶段，已有分配数和本批续跑命令|
|reports-ch1/registration|开跑前批次清单、随机流状态、源码与依赖指纹|
|reports-ch1/versions|每批登记时的独立源码、配置与权重|
|reports-ch1/runs|原始单机帧与会话清理回执|
|reports-ch1/results|每批逐局、逐房、触发、落地、交互等数据表|
|reports-ch1/learn|批量搜索、权重、每轮曲线与恢复存档|
|reports-ch1/replay|不用启动游戏的离线回放|
|calibration/ch1|本轮控制器、采集、评分、实验和打包代码|
|configs/ch1|当前模型和实验参数|

独立复算以原始记录为准。以下程序仅在新目录中重建分析和可视化。请使用不同的输出名以保留首次结果。

```powershell
.venv/Scripts/python.exe calibration/ch1/panels.py another-summary
.venv/Scripts/python.exe calibration/ch1/watch.py example-replay cast01/3 park02/3
.venv/Scripts/python.exe calibration/ch1/publish.py AnotherReport
```

## 局部训练

GPU 搜索由 search.py 执行，预先划分基础几何，再扰动位置、速度、时序和敌人相位。实际安全标签必须有真机后效证据。运行 search.py 时，已完成的同名训练不会改写，未完成的训练会从已有 last.pt 恢复。停止客户端后才运行以下训练命令。

```powershell
$env:CUBLAS_WORKSPACE_CONFIG=":16:8"
$env:OMP_NUM_THREADS="2"
.venv/Scripts/python.exe -u calibration/ch1/search.py another-flight
```

## 真实测试与恢复

真实输入限已验证的本地隔离桥、对应 Steam 版本、原有采集端依赖和单个自有客户端进程。正式数据来自正常按键与事件，不允许修改角色、直接切关、改变随机结果、提前读路线或使用固定按键回放。已有个人客户端或临时插件时不启动。工作区上两级的 work/chapter1 保存进程锁、受保护存档指纹摘要和临时日志，不分发私人游戏数据。任何隔离回执失败时停止真机写入，保留现场，离线工作仍可继续。

开机或会话恢复时先查看 STATUS.md、progress.json、会话末次状态和系统内已有 Skul 进程。仅在未完成的批次已确认没有活动客户端且原档指纹无变化时使用该批的命令。已开始但未返回的分配标记技术失败，保留其原文件，不从游戏中途重来，不覆盖成绩。下面以首个已关闭批次说明格式，它不会重打已分配的局。

```powershell
.\Run-Chapter1.ps1 -Batch gate01
```

如果真机会话已完成但未进行房间统计，使用 `calibration/ch1/grade.py 批次名`。整章批次独立使用 `calibration/ch1/independent_chapter.py --runs 批次名 --write`。它们都不覆盖既有分析目录。重新计分在全新解压副本的其他输出目录进行。完整章的确认批必须在首个真实成功并冻结后登记，独立十局所有分配全部执行。

## 章节实验复核

每批入口和计分路径见 `reports-ch1/registration/<批次>.json`。同名配置在批次启动后不再改动。分别查看开发、专项和正式记录。入口开发的重复组会登记 development_recheck。每次都从入口实时操作，所有结果单列。独立计分不依赖在线策略。选择表与错误诊断只能在整批结束后读取。建议在增量包的新解压副本中使用未占用的输出名。

```powershell
.venv/Scripts/python.exe -ISB calibration/ch1/independent_chapter.py --runs entry01 chap10 chap11 chap12 chap13 boss07
.venv/Scripts/python.exe -B calibration/ch1/recheck.py --one chap13 --ids 2
.venv/Scripts/python.exe -B calibration/ch1/chapter_table.py local-comparison chap10 chap11 chap12 chap13
.venv/Scripts/python.exe -B calibration/ch1/threat_eval.py local-line chap10 chap11 dev03 gate03
.venv/Scripts/python.exe -B calibration/ch1/dashwindow.py local-dash chap12 chap10 chap11 gate03
.venv/Scripts/python.exe -B calibration/ch1/air_data.py local-air chap10 chap09 chap08 chap07 chap06 chap05 chap04 dev03 dev02
```

不同入口都用室内坐标重建几何，动作决策不读取分配编号或预知路线。每次结算都以同一局的真实响应、生命增减和敌人状态为准。途中没有见到的场景不补值。派生表只计真实到达，首战离房失败记零的列单独列出。path01 是首次按英文词根识别商店的派生结果，漏掉了商店，保留为反例。从 path02 开始改用实际商店组件进行分类。重算时不会回写先前的原始轨迹与评分。

仅 chap14 使用兼容入口 `.\Resume-Chapter1.ps1 -Batch chap14` 解决老版同名 Python 模块歧义。它在第一帧前加载已登记版本的模块，保留原隔离检查。无游戏分配发生的两次启动失败留在 logs。再次运行已经关闭的真实批次没有必要。请优先采用离线复核。查看 [启动诊断](reports-ch1/diagnosis/chap14/launch.json) 和 [开发记录](docs/Chapter1-log.md)。

### 接触预警的独立训练

此分支与局部运动学习分开。训练与游戏错峰。在有 CUDA 的研究机上，从本地历史记录重新构建数据，验证标签来源后训练三个随机种子。训练目录的 config.json、学习曲线、last.pt、每四轮权重以及验证选型和留出统计分别保留。使用原样本已有文件进行训练前会校验 SHA。

```powershell
$env:CUBLAS_WORKSPACE_CONFIG=":16:8"
$env:OMP_NUM_THREADS="2"
$env:OPENBLAS_NUM_THREADS="1"
.venv/Scripts/python.exe -Bu calibration/ch1/contact_data.py local-telegraph
.venv/Scripts/python.exe -Bu calibration/ch1/contact_train.py local-telegraph local-risk
```

原训练的选型见 [selected.json](reports-ch1/contact/telegraph1/risk01/selected.json)，所有候选均未用于正式防御。真实运行由游戏时相、接触历史和动作回执判断能否中断。该模型的接触概率不能用作恶劣局面的必伤证明。

### 首胜与独立复核

```powershell
.venv/Scripts/python.exe -ISB calibration/ch1/witness.py --runs chap16
.venv/Scripts/python.exe -ISB calibration/ch1/witness.py --runs boss07 --practice
.venv/Scripts/python.exe -Bu calibration/ch1/verify_forecast.py
.venv/Scripts/python.exe -Bu calibration/ch1/modelcheck.py Chapter1-FirstWin chap16 2
.venv/Scripts/python.exe -Bu calibration/ch1/watch.py new-example chap16/2 chap16/0
node calibration/ch1/check-monitor.cjs reports-ch1/replay/new-example.html 2
```

modelcheck.py 使用放在 SkulGym 同级的推理包，在独立临时目录解压并校验权重和依赖。输入是单独的原始观测，按键由新实例逐帧推理。若单独收到第一章推理包，解压后在其中执行 `python -IB calibration/ch1/portable.py` 即可验证随附回执。还可使用 `from agent import SkulAgent` 加载控制器。Windows 本地环境要和观测方保持同一物理步长。没有图像识别或键鼠宏。

回放可以通过房间下拉框定位或在本地文件链接后追加 `#run=0&tick=27492` 跳到对应输入帧。已有 `best.html` 是首胜原件。增加房间索引的正反例在 `chronicle.html` 中。原始事件压缩行与经过取整的几何回放分开保存。独立计分一律从原始记录读取，回放不用于推理。

复做浏览器交互测试时可在单独工作目录使用 Node.js 和 playwright-core 1.66，令 NODE_PATH 指向其 node_modules，SKUL_BROWSER 指向本机原有 Chrome。运行 `node calibration/ch1/check_pages.cjs 新截图目录 reports-ch1/replay/chronicle.html ../SkulGym-Chapter1-FirstWin.html`。浏览器用临时目录、关闭网络、停用 GPU，测试后正常退出。此测试只用于显示校验，验收计分不要求安装浏览器。

## 最终确认的证据检查

最终版本的推理包是 `SkulAgent-Chapter1-R2.zip`，首次通关包保留在同一目录。最终十局对应 final02。除开发样例外，建议复查全部正式成功，而非单选一局。复查时，先校验原始结果，再按独立结算层核对目标生命和交易。最终控制器与首次开发通关的旧版本均可在增量包顶层找到。

```powershell
.venv/Scripts/python.exe -ISB calibration/ch1/independent_chapter.py --runs chap16 final01 chap17 final02
.venv/Scripts/python.exe -ISB calibration/ch1/outledger.py --runs chap16 final01 chap17 final02
.venv/Scripts/python.exe -ISB calibration/ch1/witness.py --runs chap16 final01 chap17 final02
.venv/Scripts/python.exe -ISB calibration/ch1/invoice.py --runs final01 final02
.venv/Scripts/python.exe -ISB calibration/ch1/frames.py final02 4 19671 --radius 2
.venv/Scripts/python.exe -Bu calibration/ch1/blackout.py chap17 1
.venv/Scripts/python.exe -Bu calibration/ch1/modelcheck.py Chapter1-FirstWin final01 6
foreach ($i in 1,3,5,8,9) {
    .venv/Scripts/python.exe -Bu calibration/ch1/modelcheck.py Chapter1-R2 final02 $i
    if ($LASTEXITCODE) { throw '推理不一致' }
}
```

附带独立审查包时，可把 `--root ../SkulGym-Chapter1-Delivery-Audit.zip` 传给只用标准库的独立程序。输出与历史原始记录分开。原始 final01 回放保留当时的输出口径，查看第一批应优先使用 final01-net.html。最终组直接用 final.html。回放页的位置按 0 至 9 编号，支持在文件名后追加 `#run=3&tick=32221`。

完整报告从封存数据生成。原工作区或已合并的副本内可用 `.venv/Scripts/python.exe -Bu calibration/ch1/publish.py LocalReport` 另存一份。运行时间和输出文件名会变化。不要对已完成的正式组继续发起新的游戏采集。

[总表](reports-ch1/acceptance.csv) · [逐局](reports-ch1/cohorts/final/starts.csv) · [主题索引](docs/Chapter1-runbook.md) · [结论与限制](docs/Chapter1-log.md)

### 一条命令复核交付

完整项目内，或在解压独立复核包后进入 SkulGym 子目录，可只用 Python 标准库执行以下检查。

```powershell
python -ISB calibration/ch1/verify_delivery.py --all-gates
```

也能从本地完整项目直接检查独立 ZIP，无需解压。带 --root 和压缩包路径时会额外重新计算包内所有清单成员的 SHA256。

```powershell
python -ISB calibration/ch1/verify_delivery.py --root ../SkulGym-Chapter1-Delivery-Audit.zip --all-gates
```

此程序会重新计算三批房间门槛、两批整章分母、各自开发来源、每一个正式成功与两版开发成功。它会读取所有正式起点的原始事件，核对资源和战斗，再对胜局重建额外的非重叠扣血和死亡事件、交互、装备、跨章与停止证据。所有核验均离线完成，既不接触个人资料也不会自行重开游戏。完整策略重新推理则另用 Reproduce-Chapter1.ps1。
