"""Recompute the headline metrics from raw trial data, then emit portable tables."""

import argparse
import csv
import json
from pathlib import Path

LABELS = {
    "cuda": "Warp CUDA · 独立输出",
    "rust": "Rust CPU · 独立输出",
    "reuse": "Warp CUDA · 复用输出",
    "legal": "Warp CUDA · 复用输出并筛选合法动作",
    "rust-reuse": "Rust CPU · 复用输出",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("reports/benchmark.json"))
    parser.add_argument("--out", type=Path, default=Path("reports/TABLES.md"))
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    host = data["host"]
    opts = host["args"]
    records = data["runs"]
    source = list(csv.DictReader(args.input.with_suffix(".csv").open(encoding="utf8")))
    assert len(source) == len(records) == len(opts["sizes"]) * len(opts["modes"])
    assert len({r["rules"] for r in records}) == 1
    table = {}
    for row, stored in zip(records, source, strict=True):
        r = row["summary"]
        assert all(str(v if v is not None else "") == stored[k] for k, v in r.items())
        ts = row["trials"]
        assert len(ts) == opts["trials"]
        calls = sum(x["calls"] for x in ts)
        frames = sum(x["physics"] for x in ts)
        elapsed = sum(x["seconds"] for x in ts)
        assert calls == r["calls"] and round(calls * r["n"] / elapsed) == r["decisions_s"]
        assert round(frames / elapsed) == r["physics_s"]
        assert round(elapsed * 1e6 / calls, 3) == r["batch_us"]
        assert len(row["nvml"]) == r["nvml_samples"]
        if not r["mode"].startswith("rust"):
            assert round(sum(x["events_ms"] for x in ts) * 1000 / calls, 3) == r["cuda_event_us"]
        table[r["mode"], r["n"]] = r
    lines = [
        "# 全量基准表",
        "",
        f"{host['timestamp']}  ·  {host['gpu']}  ·  {host['cpu']}",
        "",
        f"每项 {opts['trials']} 轮，Rayon {opts['threads']} 线程，CUDA 每块 {opts['block']} 线程。"
        "按各轮总工作量除以总耗时，CSV 与原始计数已经交叉校验。详见[计时口径](PERFORMANCE.md)。",
        "",
        "## 每秒环境决策步",
        "",
        "| 并行数 | " + " | ".join(LABELS[m] for m in opts["modes"]) + " |",
        "|---:|" + "---:|" * len(opts["modes"]),
    ]
    for n in opts["sizes"]:
        rates = [f"{table[m, n]['decisions_s']:,}" for m in opts["modes"]]
        lines.append(f"| {n:,} | " + " | ".join(rates) + " |")
    for mode in opts["modes"]:
        lines.extend(
            [
                "",
                "## " + LABELS[mode],
                "",
                "单位为步/秒、微秒、MiB 和百分比。批量时间取摊销平均值，阻塞延迟取单独同步的样本。"
                "环境和峰值两列只计 PyTorch 活跃分配的增量，整卡包含桌面和其他进程。",
                "",
                "| 并行 | 决策/秒 | 物理/秒 | 批量 | 重置 | 阻塞 P50 / P95 | 环境 / 峰值 | 整卡峰值 | GPU | 进程 CPU / 全机 CPU |",
                "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for n in opts["sizes"]:
            v = table[mode, n]
            lines.append(
                f"| {n:,} | {v['decisions_s']:,} | {v['physics_s']:,} | {v['batch_us']:.3f} | "
                f"{v['reset_us']:.3f} | {v['isolated_p50_us']} / {v['isolated_p95_us']} | "
                f"{v['env_mib']} / {v['torch_peak_mib']} | {v['device_peak_mib']} | {v['gpu_device_pct']} | "
                f"{v['cpu_process_pct']} / {v['cpu_system_pct']} |"
            )
    lines.extend(["", "规则与接口指纹 `" + records[0]["rules"] + "`。", ""])
    args.out.write_text("\n".join(lines), encoding="utf8")
    print(f"Verified {len(records)} rows, {sum(len(x['trials']) for x in records)} trials")


if __name__ == "__main__":
    main()
