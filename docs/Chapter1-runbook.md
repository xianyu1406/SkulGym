# 普通第一章的运行与证据

本分支在 V5.6 项目中追加。首次运行前先查看根目录 STATUS.md、reports-ch1/progress.json 和待测批次的注册文件。所有已经封存的原始结果只读。客户端只运行单个受保护的测试实例。控制器从入口驱动到下一章可控后的第一个已验证位移，动作确认后停止。结果与分配需由独立程序复核。

## 已实现的流程

- 先用同一批 50 个起点分别验证 A 和候选，每批共 100 局。gate03 通过后开放章节阶段。
- 本轮实际存档指纹汇总只保留摘要。启动会验证隔离组件、构建版本、原存档状态，退出核对客户端归属、原档一致与组件移除。所有运行命令均在本地执行。
- 正式组只能依赖已有开发通关的版本与权重。一次登记分配十个未使用过的种子。seed RNG 的初态、全部抽取、去重记录和终态随方案封存。禁止预先进入这些种子查看房间。正式测试执行中不读取逐局战果。
- 已经完成且未达标的正式组允许原样转作研发复测。读取该组数据诊断以前即失去盲测资格。普通开发不修改游戏规则或角色数值。未完局不会接续读取原游戏状态，技术失败保留在原组。
- 复测之后用同一版本的开发通关证据重新登记全新的确认组。首次结果不能被后来结果覆盖。

## 证据阅读顺序

1. 每次分配先看 registration 的计划、版本与依赖，再看 runs 批次下的 session.json。原始流包含入口、决策和逐帧回执。重置之间不保留任何开发答案。
2. results 批次下的 chapter-proof.json、chapters.csv 和 steps.json 包含该批原始验收及沿途资源。首阶段房间测试用独立的 gate.json 计分。两个入口不可互换。
3. outgoing 子目录保留同目标嵌套伤害的核对结果，exchanges 保留修正后的玩家受伤、动作冲突与失效索引。阅读实际输出时优先使用 outgoing 去重值。单独动作片段的预测或警报不能证明已减少伤害。
4. champions 目录保存正式封存前的计时、源码和权重摘要。witness 再次验证死亡、开箱、离场、下一章和停止事件，检查引擎计数与实体身份。多次变化或计数跳增不重复计算胜局。
5. 所有可视化回放使用实际记录的物理帧，不含原游戏资产和真实画面。各帧的标签和交互均可在对应 JSONL 流中核实。

## 离线操作范例

```powershell
.venv/Scripts/python.exe -ISB calibration/ch1/frames.py chap16 2 27492 --radius 2
.venv/Scripts/python.exe -ISB calibration/ch1/frames.py final01 6 31124 --radius 0
.venv/Scripts/python.exe -ISB calibration/ch1/outledger.py --runs chap16 final01
.venv/Scripts/python.exe -ISB calibration/ch1/witness.py --runs chap16 final01
.venv/Scripts/python.exe -Bu calibration/ch1/recheck.py --one chap14 --ids 2
```

`--root` 可以指定独立复核 ZIP，入口为 frames.py、independent.py、independent_chapter.py、outledger.py 和 witness.py。默认根目录为当前完整工程。不要关闭 Python 断言。核对输出和成绩时不使用 --write。初次离线导出新批次的顺序为 independent_chapter.py、outledger.py、witness.py。输出不会覆盖已归档的结果。

## 意外中断

在本机检查 `Get-Process Skul -ErrorAction SilentlyContinue` 与该会话的进程归属。遇到现有用户客户端或存档指纹变化时不能强制结束进程或覆盖文件。先完成仅使用已关闭批次的离线工作。仅在上次会话无遗留游戏进程和隔离组件且正式存档未变时，执行 STATUS.md 的命令继续未开始的分配。chap14 的历史模块重名处理另见 Chapter1-log.md。已完成的批次无需重新启动。

当前正式实验的停止条件为同一冻结版本新开局 10 局中至少完成 3 局，并出现两条不同的实际成功路线。即使通过，数据也不足以说明总体胜率或优于人类。此项目没有自动开始下一章的任务。
