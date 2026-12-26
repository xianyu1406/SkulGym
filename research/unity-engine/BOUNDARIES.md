# 第九版独立复算方法

本包提供可在无游戏、无模型、无额外 Python 包时验证的计量示例。原版游戏的实际运行只在具备独立安装和原始材料的本机进行。包内没有发起游戏、远端计算、下载或改写用户存档的入口。复查读数之间的算术关系与核实原始游戏世界是两种任务。

解压后进入目录。可用 Python 3.13 运行下列命令。

~~~powershell
python -B -S -m unittest discover -q
python -B -S frame_page_plus.py 本地报告.html
python -B -S paired_completion.py matched-results/censored-work26.json
python -B -S native_capacity_export.py matched-results/native-width-upper26.json
python -B -S native_capacity_export.py matched-results/native-width-title2_26.json
python -B -S native_capacity_export.py matched-results/native-width-title3_26.json
python -B -S wire_account.py matched-results/realtime-reply26.json
python -B -S clock_transfer.py matched-results/variable-residual26.json
~~~

报告生成只接受新的文件名。既有输入时钟、复位、实际曝光、动作窗口、接续调度等材料分别见 PORTABLE.md 和 NATIVE_EXAMPLES.md。

## 新增范围

1. 相同游戏输入下，核实每一批动作和实际更新是否到达。统计未完成的尾部。只用四次冷启动均完整并互相匹配的游戏入口计算严格速度，另列在第一次差异之前的相同帧位置。禁止用死得更快的轨迹填补缺口。
2. 不同进程采用同一单调计时轴，复算每个批次的累计工作、有效重叠、实际 CPU 和资源低点。七八九路的后续 48 个客户端与前八路的 99 个客户端分开。三同时初始化的独立条件已包含在该模式全量集合中。不同文件不宜直接相加。
3. 相同输入频率下，分别核算实际更新、相邻更新的等待和完整外部循环时间。内层速度和外层吞吐不能相乘。输入包只允许按序应用每一个有效按键，原生中途结束要扣除未用尾部。
4. 当物理周期随场景改变时，使用第一个时钟状态和随后的真实时间增量逐步复算固定更新次数。不能用实际结果反过来修改初值。反推相容区间另列。不需要重建游戏世界，不对未来时间缩放作预测。最后一个没有下一次入口时钟的控制保留在工作量中，不纳入该公式的验证。

## 数据边界

配对和重复使用的起点不是不同游戏。每个新平台都需要重新定义按键确实生效、一次真实逻辑更新、原生结局、回调终止和不可达状态。样本在本机的速度、内存和线程选择不能直接外推到其他玩家的机器或未测试的地图。测量材料中没有提供可用于训练的正式面板种子。
