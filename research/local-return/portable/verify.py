"""Check the local transfer kit and its synthetic fixtures. No live game is touched."""

from pathlib import Path
import hashlib, importlib.util, subprocess, sys, json, os, shutil


def check(q, text):
    if not q:
        raise ValueError(text)


def test(root):
    if not __debug__:
        raise RuntimeError("Tests require Python without -O")
    book = json.loads((root / "manifest.json").read_bytes())
    for path, expected in book["files"].items():
        f = root / path
        check(f.is_file() and f.resolve().is_relative_to(root), "invalid path " + path)
        check(hashlib.sha256(f.read_bytes()).hexdigest() == expected, "changed " + path)
    print("PASS manifest", len(book["files"]), flush=True)
    args = [sys.executable, "-B"]
    subprocess.run(
        [
            *args,
            "-m",
            "unittest",
            "test_fieldkit",
            "test_transfer",
            "test_decision_evidence",
            "test_finite",
        ],
        cwd=root,
        check=True,
    )
    for command in ("demo_transfer.py", "finite_review.py", "finite_notes.py"):
        subprocess.run([*args, command], cwd=root, check=True)
    if shutil.which("node"):
        subprocess.run(["node", "finite_verify.cjs"], cwd=root, check=True)
    import attrition, crossed_precision, lineage_check, coverage_core, precision

    for f in [
        attrition.tests,
        crossed_precision.test,
        lineage_check.tests,
        coverage_core.tests,
        precision.sanity,
    ]:
        f()

    def cli(*cmd, code=0):
        p = subprocess.run(
            [*args, "lab.py", *cmd],
            cwd=root,
            capture_output=True,
            env=dict(os.environ, PYTHONUTF8="1"),
        )
        check(
            p.returncode == code,
            " / ".join(cmd) + " failed: " + p.stderr.decode("utf8", "replace")[:160],
        )
        return json.loads(p.stdout)

    signals = cli("events", "samples/events.jsonl")
    check(
        signals["events"] == 3
        and signals["by_branch"]["protect"]["response"] == 2
        and signals["by_branch"]["protect"]["scheduled"] == 1,
        "action testimony",
    )
    cutoff = cli("partitions", "samples/partition.json")
    check(cutoff["checks"]["holdout"]["status"] == "disjoint", "good split")
    suspect = cli("partitions", "samples/related.json", code=2)
    check(suspect["checks"]["holdout"]["overlap"] == ["root"], "bad split")
    verify = cli("paired", "samples/games.csv", "baseline", "candidate")
    check(verify["n"] == 4 and verify["difference"] == 0.25, "paired comparison")
    response = cli("required", "samples/stages.json", "candidate", "baseline")
    check(
        response["required"]["stages"]["end"]["target"]["difference"] == 1,
        "stage accounting",
    )
    state = cli("goal", "samples/progress.json")
    check(state["matches"] and state["confirmed_command"] is None, "goal confirmation")
    if importlib.util.find_spec("numpy") is not None:
        import training_order, horizon_masks, censored_score, motion_core

        subprocess.run([*args, "training_order.py"], cwd=root, check=True)
        for f in [horizon_masks.tests, censored_score.tests, motion_core.tests]:
            f()
        print("PASS optional NumPy checks")
    else:
        print("SKIP optional NumPy examples. Core utilities verified.")
    print("PASS local package, sample commands, and finite numerical checks")


if __name__ == "__main__":
    test(Path(__file__).resolve().parent)
