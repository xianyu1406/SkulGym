import json
import subprocess
import sys
from pathlib import Path

import pytest
import torch

from skulgym import Rules, bench, viewer
from skulgym.native import LIB
from skulgym.replay import Tape

ROOT = Path(__file__).resolve().parents[1]


def test_layout_schema_checked():
    subprocess.run([sys.executable, str(ROOT / "tools/generate.py"), "--check"], check=True)
    assert Rules.load(ROOT / "configs/arena.json") == Rules()


@pytest.mark.skipif(not LIB.exists(), reason="requires Rust")
def test_meter(tmp_path, monkeypatch):
    target = tmp_path / "smoke"
    modes = ["rust"]
    if torch.cuda.is_available():
        modes.extend(["cuda", "legal", "reuse"])
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "skulgym-bench",
            "--out",
            str(target),
            "--sizes",
            "32",
            "--modes",
            *modes,
            "--seconds",
            "0.01",
            "--trials",
            "1",
        ],
    )
    threads = torch.get_num_threads()
    try:
        bench.main()
    finally:
        torch.set_num_threads(threads)
    data = json.loads(target.with_suffix(".json").read_text())
    assert [x["summary"]["mode"] for x in data["runs"]] == modes
    for r in data["runs"]:
        s = r["summary"]
        assert s["physics_s"] >= s["decisions_s"] > 0
        assert s["seconds"] > 0 and s["reset_us"] > 0 and s["batch_us"] > 0
        assert s["mode"] == "rust" or s["cuda_event_us"] > 0


def test_screenshot_and_file_playback(tmp_path, monkeypatch):
    path = tmp_path / "demo.npz"
    png = tmp_path / "lab.png"
    base = [
        "skulgym",
        "--device",
        "cpu",
        "--num-envs",
        "32",
        "--index",
        "17",
        "--screenshot",
        str(png),
    ]
    monkeypatch.setattr(sys, "argv", [*base, "--record", str(path), "--frames", "82"])
    viewer.main()
    Tape.load(path).verify()
    assert png.stat().st_size > 2000
    monkeypatch.setattr(sys, "argv", [*base, "--replay", str(path), "--frames", "100"])
    viewer.main()
    assert png.stat().st_size > 2000


def test_render_free_process():
    code = """import sys
from skulgym import SkulGym
e=SkulGym(4,device='cpu')
e.step(e.actions)
assert 'pygame' not in sys.modules
"""
    subprocess.run([sys.executable, "-c", code], check=True)
