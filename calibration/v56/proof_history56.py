from common56 import *
from collections import Counter
import zipfile, io


def verify_old(dest):
    with zipfile.ZipFile(OUT / "SkulGym-V5.5-Audit.zip") as archive:
        for entry in archive.read("SHA256.txt").decode().splitlines():
            h, name = entry.split("  ", 1)
            assert hashlib.sha256(archive.read(name)).hexdigest() == h

        def supplied(name):
            return list(
                csv.DictReader(
                    io.StringIO(archive.read("data/" + name + ".csv").decode("utf-8-sig"))
                )
            )

        for name, file, cols, names in [
            (
                "accounting",
                "adjustments",
                ["phase", "id", "tick"],
                {
                    "health_down": "damage",
                    "health_up": "heal",
                    "before_hp": "pre",
                    "after_hp": "end",
                    "taken_delta": "taken",
                    "before_shield": "pre_shield",
                    "after_shield": "end_shield",
                },
            ),
            (
                "runs",
                "runs",
                ["phase", "id"],
                {
                    "frames": "frames",
                    "logged_loss": "logged_loss",
                    "logged_heal": "logged_heal",
                    "health_down": "damage",
                    "health_up": "heal",
                    "lethal_excess": "overflow",
                    "shield": "shield",
                },
            ),
            (
                "prediction",
                "warnings",
                ["phase", "id", "method"],
                {
                    c: c
                    for c in "decisions targets target_hp warned_hits warned_hp alerts correct late unknown no_hit_in_20".split()
                },
            ),
            (
                "unbound-ranged",
                "unbound",
                ["phase", "id", "level", "tick"],
                {
                    "x": "x",
                    "y": "y",
                    "vy_pre": "pre_vy",
                    "source": "uid",
                    "source_x": "event_x",
                    "source_y": "event_y",
                    "hp": "damage",
                    "previous": "previous",
                },
            ),
            ("timeouts", "tails", ["phase", "id"], {"remaining": "remaining", "span_x": "span"}),
        ]:

            def data(rows, fields):
                return Counter(
                    tuple(
                        [
                            *(r[k] for k in cols),
                            *(float(r[f]) if r[f] != "" else None for f in fields),
                        ]
                    )
                    for r in rows
                )

            a = data(supplied(name), names.keys())
            b = data(csvread(dest / (file + ".csv")), names.values())
            assert a == b, (file, (a - b).most_common(2), (b - a).most_common(2))
            print("cross-check", name, a.total(), len(names))
    records = csvread(dest / "runs.csv")
    assert len(records) == 207 and sum(int(r["frames"]) for r in records) == 641433
    assert not any(float(r["abs_residual"]) or int(r["unmatched"]) for r in records)
    events = csvread(dest / "contacts.csv")
    previous = csvread(V55 / "results/contacts.csv")
    k = lambda q: (
        q["phase"],
        int(q["id"]),
        int(q.get("t", q.get("tick"))),
        int(q.get("source", q.get("uid"))),
        float(q.get("hp", q.get("damage"))),
    )
    a = Counter(k(q) for q in events if float(q["damage"]) and int(q["uid"]))
    b = Counter(k(q) for q in previous if float(q["hp"]) and int(q["source"]))
    assert a == b
    print("Matched actual damage receipts", a.total(), flush=True)


if __name__ == "__main__":
    verify_old(OUT / "history")
