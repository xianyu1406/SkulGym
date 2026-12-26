# 第十版高保真游戏实验复算工具

解压到新的普通目录。在该目录使用 Python 3.11 或更新版本。没有游戏、用户进度、模型或第三方依赖。只在本地生成结果文件和来源清单。

```powershell
python -B -S -m unittest discover -q
python -B -S workload_report.py 实验结果.html
python -B -S era_contrast.py matched-results/engine-era-26.json
python -B -S native_capacity_export.py matched-results/hero-capacity26.json
python -B -S residual_followup.py matched-results/phase-outcome26.json
python -B -S scene_costs.py matched-results/scene-costs26.json
```

在浏览器中打开生成的 HTML，可以比较场景、计时口径和并发上限。图表采用已保存的历史测量。页面没有远程请求，不读取电脑当前负载，也不启动游戏。重建请使用新的文件名。

## 复算范围

- 单路同一时段对照用四种设置和位置平衡的顺序，复算相同应用环境中改变工作线程的影响，再比较完整设置。要求每帧输入、物理和回调均已独立核查。
- 并发统计从每条进程的相对起止时刻恢复共同时间。不同工作量的档位不能串成速度曲线。勇者的高并发复测是其全体数据的子集，禁止两份重复计数。
- 场景切换统计区分真实加载等待和有效进度。只有游戏地图缺失、时间冻结及存在未完成加载同时满足才试验加载预算配置。实机完整状态仍有差异。
- 控制物理余量能解释部分减速时刻。复算区分实际结束、到达预算和重复阵亡，另列底层输入差异。时钟交接和可用性验证提供合成测试和失配拒绝示例。
- 时间序列和有界复算脚本可以迁移到其他引擎。新环境仍需给出自己的动作、时钟、物理更新、启动边界、状态投影和终止语义。此包没有证实模型跨游戏迁移。

sources.json 逐一列出载荷文件的 SHA-256。校验成员只能确认文件与清单相符。受限原件与控制录像留在测量主机，公开数据用于验证计数、配对、时间、汇总和判据。结果取决于已采集的证据和选择的工作量。
