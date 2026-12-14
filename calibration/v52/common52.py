from pathlib import Path
import sys, json, gzip, hashlib, datetime, csv

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports-v5.2"
CFG = ROOT / "configs/v5.2"


def now():
    return datetime.datetime.now().astimezone().isoformat()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write(p, obj):
    p = Path(p)
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(
        json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=1),
        encoding="utf8",
        newline="\n",
    )


def read(p):
    return json.loads(Path(p).read_bytes())


def lines(p):
    with gzip.open(p, "rt", encoding="utf8") as f:
        return [json.loads(r) for r in f]


def csvout(p, data):
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in data for k in r)))
        w.writeheader()
        w.writerows(data)


def csvread(p):
    with p.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def verify(files):
    for p, h in files.items():
        if sha(ROOT / p) != h:
            raise ValueError(p)


def check(meta):
    assert all(meta[k] for k in ("isolated", "save_unchanged", "matched", "removed", "game_exited"))
    assert meta["build"] == "20492693" and meta["version"] == "v1.09.02.3a3"
