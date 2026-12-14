"""Produce a CPU deployable model bundle and test from a clean location."""

from basech import *
from portable import minimal
from release55 import artifact_files
import tempfile, subprocess, ast


def actor_modules(source, scope):
    pool = {p.stem: p for p in (source / "calibration/ch1").glob("*.py")}
    pending = ["basech", "brain", "grade"]
    if scope != "room":
        pending.extend(["chapter", "journey"])
    required = set()
    while pending:
        k = pending.pop()
        if k in required:
            continue
        tree = ast.parse(pool[k].read_text(encoding="utf8"))
        required.add(k)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            elif isinstance(node, ast.Import):
                names = [v.name for v in node.names]
            else:
                continue
            pending.extend(key for key in names if key in pool and key not in required)
    assert not ({"livech", "contact_train", "search", "protocol", "chapterplan"} & required)
    return sorted(required)


def build(tag, name, example_names, scope="room", extra=(), directory=None):
    registry = read(lockfile(name))
    arm = registry.get("candidate") or registry["arm"]
    source = LOG / "versions" / name
    root = (Path(directory) if directory else ROOT.parent) / f"SkulAgent-{tag}.zip"
    assert not root.exists()
    files = {f.relative_to(ROOT).as_posix(): f for f in artifact_files()}
    for n in ("common56", "policy56", "route56", "risk56", "ledger56", "freeze56"):
        key = "calibration/v56/" + n + ".py"
        files[key] = ROOT / key
    for key in ("START-V56.md", "calibration/v55/score55.py", "calibration/ch1/portable.py"):
        files[key] = ROOT / key
    names = actor_modules(source, scope)
    for n in names + list(extra):
        key = "calibration/ch1/" + n + ".py"
        files[key] = source / key
    for f in (source / "configs/ch1").glob("*"):
        files[f.relative_to(source).as_posix()] = f
    prefix = "SkulAgent-" + tag + "/"
    data = []
    for g, i, end in example_names:
        t = runs(g)[i]
        case = dict(arm=t["arm"], scope=scope, need=t.get("need", 1), excerpt=True)
        rows = []
        for row in stream(batch(g) / t["file"]):
            if row["kind"] == "intro":
                continue
            if row["kind"] == "decision" and row["t"] >= end:
                break
            if "state" in row:
                row["state"] = minimal(row["state"], scope)
            rows.append(row)
        data.append(dict(meta=case, sample=rows))
    intro = """# SkulAgent　实时动作与回执

解压后使用 Python 3.13 和 NumPy 2。执行 `python -IB calibration/ch1/portable.py` 逐帧核对样例。样例是先前真实观测的片段，始终独立重算决策。

```python
from agent import SkulAgent
agent = SkulAgent(scope="room", rooms=1)
agent.reset(initial_observation)
while True:
    action = agent.act()
    state = step_one_frame(action["mask"])
    receipt, status = agent.observe(state)
    if status:
        break
```

`step_one_frame` 是宿主已有的合法输入与观测回调。精简包只含推理逻辑、权重及回执测试。每物理帧恰好一次 act 和一次 observe，连续两房不在过门时调用 reset。新开局应使用新实例。真实客户端只通过完整工程的隔离入口运行。服务器端没有模型或数据依赖。
"""
    if scope != "room":
        intro = intro.replace('scope="room", rooms=1', 'scope="entry"')
    if scope != "room":
        intro += "\n本包使用实时可见遥测和已发生的事件回执，不包含游戏客户端、原始存档和未来路线。默认 scope 为 entry。从普通第一章入口开始即可，无需指定关卡序号或种子。单独关底采集时应另用 scope 为 boss 的实例。请勿以关底练习替代真实整章验证。\n"
    with zipfile.ZipFile(root, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for k, v in sorted(files.items()):
            z.write(v, prefix + k)
        z.writestr(
            prefix + "agent.py",
            'from pathlib import Path\nimport sys\nsys.path.insert(0,str(Path(__file__).resolve().parent/"calibration/ch1"))\nfrom portable import SkulAgent\n',
        )
        z.writestr(prefix + "digests.json", typed({k: sha(f) for k, f in files.items()}))
        z.writestr(
            prefix + "policy.json",
            typed(dict(name=name, arm=arm, scope=scope, registry=sha(lockfile(name)))),
        )
        z.writestr(prefix + "README.md", intro)
        z.writestr(
            prefix + "examples.jsonl.gz",
            gzip.compress(("\n".join(typed(v) for v in data) + "\n").encode(), mtime=0),
        )
    # A new checkout does not have the development machine's work tree.
    scratch = ROOT / ".local-ch1" / "tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        with zipfile.ZipFile(root) as z:
            z.extractall(tmp)
        cwd = Path(tmp) / prefix
        subprocess.run([sys.executable, "-IB", "calibration/ch1/portable.py"], cwd=cwd, check=True)
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-c",
                'import sys;sys.path.insert(0,".");import agent;print(agent.SkulAgent().arm)',
            ],
            cwd=cwd,
            check=True,
        )
    print(root, root.stat().st_size, fingerprint(root))


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[3] == "entry":
        rows = read(LOG / "results" / sys.argv[2] / "steps.json")
        ids = [v["id"] for v in rows if v["full"]]
        assert ids
        build(sys.argv[1], sys.argv[2], [(sys.argv[2], i, 1200) for i in ids], scope="entry")
    else:
        build(sys.argv[1], sys.argv[2], [("dev01", i, 360) for i in (3, 10, 16, 18)])
