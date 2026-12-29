"""Read an unavailable ground plan from SGCHOOS1 without losing its observation.

The ground solver's default Plan encodes absence with a positive infinite
score and a zero Move. Only that exact sentinel is accepted as null.
Finite ground plans and all joint rows still go through the original readers.
"""
from collections import Counter
import io
import math

from air_handover import read_table
from descent_decisions import FIELDS, ROUTE, branch, compare, link_ground, one_plan
from flight_projection import consume
from joint_binary import read_tape
from threat_stream import require


def ground(src):
    payload = src.read(ROUTE.size)
    require(len(payload) == ROUTE.size, "truncated movement")
    data = dict(zip(FIELDS, ROUTE.unpack(payload), strict=True))
    if data["score"] != math.inf:
        return one_plan(io.BytesIO(payload))
    require(data["key"] == -1 and data["valid"] == data["complete"] == data["boundary"] == data["depth"] == 0
            and data["limit"] in (0, 1) and data["work"] >= 0
            and all(data[k] == 0 for k in FIELDS[FIELDS.index("source"):]), "unexpected nonfinite plan")
    data.update(score=None, score_status="no_route")
    return data


def evaluate(play, path, source="all-ground.bin"):
    require(source in ("all-ground.bin", "solve-inputs.bin"), "expected input kind")
    sites = list(read_table(play / "joint-coverage.tsv"))
    totals = Counter()
    actions, examples, changed = [], [], []
    with path.open("rb") as src:
        require(src.read(8) == b"SGCHOOS1", "unknown output")
        included, = consume(src, "<B")
        require(included == 1 and (play / source).stat().st_size >= 44, "missing ground input")
        n, attempts, skipped = consume(src, "<3i")
        require(0 <= n <= min(256, attempts) and attempts == n + skipped, "pair counts")
        for _ in range(n):
            x = dict(zip(("tick", "room", "version", "from", "goal", "x", "y", "gx"), consume(src, "<5i3f"), strict=True))
            x["old"], x["new"] = ground(src), ground(src)
            require(0 <= x["tick"] < len(sites) and (not actions or x["tick"] > actions[-1]["tick"]), "ground order")
            actions.append(link_ground(x, sites[x["tick"]]))
        for q in read_tape(play / "joint-inputs.bin"):
            t, room, version, held, winner, down = consume(src, "<5iB")
            require(0 <= t < len(sites) and t == q["t"] and room == q["geometry"]["room"] and
                    version == q["geometry"]["version"] and held == q["prior"] and
                    winner == q["units"][q["base"]]["id"] and down in (0, 1), "control identity")
            a, b = branch(src), branch(src)
            mask = int(sites[t]["final"]) & 59
            v = compare(q, a, b, bool(down), mask)
            totals["n"] += 1
            for label, value in v.items():
                if type(value) is bool:
                    totals[label] += int(value)
            if v["permission"]:
                examples.append(v)
            if v["different_key"] or v["actor"]:
                changed.append(dict(**v, before=a, after=b, issued=mask))
        require(consume(src, "<2i") == (-1, totals["n"]) and not src.read(1), "result count")
    stats = Counter()
    for a in actions:
        stats["n"] += 1
        for key, value in a.items():
            if type(value) is bool:
                stats[key] += int(value)
    return dict(controls=len(sites), attempts=attempts, omitted=skipped, platform=actions, cover=dict(stats),
                decisions=dict(totals), examples=examples, changed=changed)
