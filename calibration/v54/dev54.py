"""Small held-aside engineering checks. No new test prefix used in development."""

from common54 import *
from screen54 import task


def dev():
    rows = []
    for z, k in ((6, [2] * 72), (6, [0] * 2 + [2] * 95), (6, [2] * 52 + [0] * 7)):
        for a in ("near", "ranged", "utility"):
            rows.append(task(z, "M%02d" % len(rows), k, "adapter", "B", "mixed", a, 540))
    for z, k, mode in [
        (17, [], "high"),
        (17, [2] * 12, "high"),
        (729, [], "beyond"),
        (729, [2] * 24, "beyond"),
    ]:
        rows.append(task(z, "J%02d" % len(rows), k, "geometry", "C", mode, "route", 500))
    for z, k, m in [(336722, [], "all_three"), (471710, [], "all_three"), (694, [2] * 36, "floor")]:
        rows.append(task(z, "E%02d" % len(rows), k, "exit", "E", m, "room", 1450))
    for z in (17, 694):
        rows.append(
            task(z, "D%02d" % len(rows), [2] * 26, "continuation", "D", "floor", "continue")
        )
    blind = {r["hash"] for v in ["A", "B"] for r in read(CFG / (v + ".json"))}
    assert not blind.intersection(q["hash"] for q in rows)
    return rows


if __name__ == "__main__":
    write(OUT / "dev-order.json", dev())
