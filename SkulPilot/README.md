# SkulPilot · 真机全流程试验

这是 SkulGym 的独立 Windows 子项目。它通过本机隔离客户端观察角色、战斗、菜单和交易回读，向游戏提交按键。现有模拟训练场、历史校准脚本和 Python 包的入口保持原样。

## 可复核进度

第二轮魔镜 10 冻结评测为 **9 胜 / 10 局**。条件是满魔女天赋、首次挑战可用的 12 项魔镜科技、自主配装、独立的 selected 起始档。第 4 局卡在藤墙，计入分母。详见[逐局摘要](研究/证据/魔镜十第二轮收支与回读.json)。这组结果仅适用于当时的版本与条件。更低难度、零天赋和混合加点另行验收。

## 从源代码运行

需要 Windows x64、带 Tk 的 Python 3.13、.NET Framework 4 编译器以及本机已安装的《小骨》Steam 构建 20492693、BepInEx 5 和所用的 Unity 2020.3.34 依赖。本目录只提供控制器源码、模型参数、复核程序和筛选的测试数据。游戏、运行时依赖和个人存档均由玩家本机管理。

先退出其他小骨客户端。在本目录打开 PowerShell，把安装路径换成自己的路径。首次创建副本请预留至少 3 GB，实战记录另计。

```powershell
$env:SKUL_SOURCE = 'D:\SteamLibrary\steamapps\common\Skul'
.\Build.ps1 -Game $env:SKUL_SOURCE
python -B desktop.py
```

[使用说明](使用说明.md)介绍界面、开局、天赋、科技、配装、连续挑战和验收方法。运行目录为本项目内的 `local-work`，已经排除出 Git。首次使用前建议先做离线自检。

```powershell
python -B tests/test_core.py
python -B offline.py --exhaustive
```

单元测试和离线模型校验不会启动游戏。编译后的动态库及原始录像、动作日志、独立档案和本机研究台不随 Git 发布。自行编译会生成新的动态库摘要，历史试次仍对应原来冻结的版本。复核已有本地证据时可以用 `python -B verify.py --help` 查看输入格式。
