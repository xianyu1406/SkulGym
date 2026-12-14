"""All mutable outputs go into the 4.1 tree."""

from pathlib import Path
import csv, gzip, hashlib, json, sys

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "reports-v4"
OUT = ROOT / "reports-v4.1"
CFG = ROOT / "configs/v4.1"
sys.path.append(str(ROOT))
sys.path.append(str(ROOT / "calibration/v4"))
sys.path.append(str(ROOT / "src/skulgym/duel"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def write(p, d):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(
        json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8", newline="\n"
    )


def rows(p):
    with gzip.open(p, "rt", encoding="utf8") as f:
        return [json.loads(l) for l in f]


def csvout(p, data):
    data = list(data)
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in data for k in r)))
        w.writeheader()
        w.writerows(data)


def keyhash(keys):
    return hashlib.sha256(bytes(keys)).hexdigest()


def check_session(label, root=OUT):
    s = read(root / label / "session.json")
    assert all(s[k] for k in ["matched", "save_unchanged", "isolated", "removed", "game_exited"])
    for t in s["trials"]:
        assert sha(root / label / t["file"]) == t["sha256"]
    return s
