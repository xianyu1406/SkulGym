"""Load the portable inference archive with an isolated search path, then replay
a full raw stream under the reduced sensor contract in its own Python process."""

from basech import *
import subprocess, tempfile


def validate(tag, n, i):
    q = read(lockfile(n))
    ticket = runs(n)[int(i)]
    incoming = batch(n) / ticket["file"]
    assert sha(incoming) == ticket["sha256"] and ticket["entry"] == "entry"
    bundle = ROOT.parent / ("SkulAgent-" + tag + ".zip")
    # A new checkout does not have the development machine's work tree.
    scratch = ROOT / ".local-ch1" / "tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        dest = Path(tmp)
        with zipfile.ZipFile(bundle) as z:
            for x in z.namelist():
                assert (dest / x).resolve().is_relative_to(dest)
            z.extractall(dest)
        root = dest / bundle.stem
        info = read(root / "policy.json")
        frozen = read(lockfile(info["name"]))
        assert info["registry"] == sha(lockfile(info["name"])) and info["scope"] == "entry"
        assert (
            q["policy_sources"] == frozen["policy_sources"] and frozen["networks"] == q["networks"]
        )
        for item, digest in read(root / "digests.json").items():
            assert (root / item).resolve().is_relative_to(root)
            assert sha(root / item) == digest
        for item, value in q["policy_sources"].items():
            if item in ("livech", "independent", "independent_chapter"):
                continue
            assert sha(root / "calibration" / "ch1" / (item + ".py")) == value
        script = """import sys,json,gzip
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from agent import SkulAgent
from portable import verify_stream
from basech import stream
assert SkulAgent().scope=="entry"
pack=dict(arm=sys.argv[2],scope="entry",status=sys.argv[3])
print(json.dumps(verify_stream(pack,stream(Path(sys.argv[1])))))
"""
        result = subprocess.check_output(
            [sys.executable, "-IB", "-c", script, str(incoming), ticket["arm"], ticket["status"]],
            cwd=root,
            encoding="utf8",
        )
        frames, decisions = json.loads(result)
        assert frames == ticket["frames"]
        print(
            typed(
                dict(
                    file=bundle.name,
                    artifact=sha(bundle),
                    raw=sha(incoming),
                    version=info["registry"],
                    execution=n,
                    id=ticket["id"],
                    result=ticket["status"],
                    frames=frames,
                    decisions=decisions,
                )
            ),
            flush=True,
        )


if __name__ == "__main__":
    validate(*sys.argv[1:])
