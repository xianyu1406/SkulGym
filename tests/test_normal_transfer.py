"""Keep legacy imports independent when tests run together."""

from pathlib import Path
import subprocess, sys


def test_live_cases_in_separate_import_context():
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-B", "calibration/normal/checks.py"], cwd=root, check=True)
