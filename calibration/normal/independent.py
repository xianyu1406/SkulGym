"""Isolated standard-library record reader and physical control decoding."""

import argparse, csv, gzip, hashlib, io, json, math, sys, zipfile
from pathlib import Path
from collections import defaultdict, Counter, deque


class Archive:
    def __init__(self, p):
        self.path = Path(p).resolve()
        self.z = None
        if self.path.is_file():
            self.z = zipfile.ZipFile(p)
            names = [x for x in self.z.namelist() if x.endswith("reports-normal/TASK.md")]
            if len(names) != 1:
                raise ValueError("Ambiguous archive structure")
            self.prefix = names[0][: -len("reports-normal/TASK.md")]

    def open(self, s):
        if self.z:
            return self.z.open(self.prefix + s)
        return (self.path / s).open("rb")

    def raw(self, s):
        if self.z:
            return self.z.read(self.prefix + s)
        return (self.path / s).read_bytes()

    def exists(self, s):
        return (self.prefix + s) in self.z.NameToInfo if self.z else (self.path / s).is_file()

    def read(self, s):
        return json.loads(self.raw(s))

    def csv(self, s):
        return list(csv.DictReader(io.StringIO(self.raw(s).decode("utf-8-sig"))))

    def hash(self, s):
        with self.open(s) as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(b):
    return hashlib.sha256(b).hexdigest()


def check_close(a, b):
    assert math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=0.0001), (a, b)


def button(code):
    if 0 <= code < 18:
        return code % 3 | (0, 16, 32, 64, 128, 256)[code // 3]
    if code in (96, 97, 98):
        return {96: 24, 97: 8, 98: 2048}[code]
    if 10000 <= code < 10000 + (1 << 18):
        return code - 10000
    raise ValueError(code)


def matched_motion(log, before, end, hero):
    """Independent source/target and timing check. Require a unique
    interrupted attacker and an actual nested player-item health loss.
    """
    if any(left["id"] >= right["id"] for left, right in zip(log, log[1:])):
        return False
    sender = end["src"]
    if (
        not sender
        or sender == hero
        or before["src"] != sender
        or end["dst"] != hero
        or before["dst"] != hero
        or before["shot"]
        or end["shot"]
        or before["key"] != end["key"]
        or before["tag"] != end["tag"]
        or before["move"] == end["move"]
        or before["unity"] != end["unity"]
    ):
        return False
    if sum(v["dst"] == hero and v["kind"] in ("health", "prehp") for v in log) != 2:
        return False
    if before["shield"] <= end["shield"] or end["hp"] > before["hp"] or end["amount"] <= 0:
        return False
    actual = (before["hp"] - end["hp"]) + (before["shield"] - end["shield"])
    if abs(actual - end["amount"]) > 0.0001:
        return False
    incident = []
    retaliation = []
    motion = []
    for u in log:
        if u["unity"] != end["unity"]:
            continue
        if (
            u["kind"] == "try"
            and u["src"] == sender
            and u["dst"] == hero
            and u["id"] < before["id"]
            and u["move"] == before["move"]
        ):
            incident.append(u)
        if not before["id"] < u["id"] < end["id"]:
            continue
        if u["src"] == sender and u["kind"] == "start" and u["clip"].startswith("Hit"):
            motion.append(u)
        if (u["src"], u["dst"], u["tag"]) == (hero, sender, "Item") and u["kind"] in (
            "try",
            "prehp",
            "health",
        ):
            retaliation.append(u)
    if len(incident) != 1 or len(motion) != 1 or motion[0]["move"] != end["move"]:
        return False
    if [x["kind"] for x in retaliation] != ["try", "prehp", "health"]:
        return False
    a, b, c = retaliation
    return (
        a["id"] < motion[0]["id"] < b["id"] < c["id"]
        and a["move"] == b["move"] == c["move"]
        and b["hp"] > c["hp"]
    )


def health(old, new):
    record = [old["hp"]]
    waiting = defaultdict(deque)
    absorbed = 0.0
    owner = old["playerId"]
    impacts = []
    dead = False
    hits = []
    kills = set()
    for a in new["events"]:
        if a["kind"] == "death" and a.get("dead"):
            kills.add(a["src"])
            continue
        if a["kind"] not in ("prehp", "health"):
            continue
        tag = (a["src"], a["dst"], a["shot"], a["move"])
        if a["dst"] == owner:
            record.append(a["hp"])
        if a["kind"] == "prehp":
            waiting[tag].append(a)
        elif waiting[tag]:
            before = waiting[tag].popleft()
            loss = max(0, before["hp"] - a["hp"])
            if a["dst"] == owner:
                absorbed += max(0, before["shield"] - a["shield"])
                if loss:
                    impacts.append((a["src"], loss))
                    dead |= bool(a["dead"] and a["hp"] == 0)
            if loss and a["src"] == owner and a["amount"] > 0:
                hits.append((a["dst"], loss, a["hp"] == 0))
        elif a["dst"] == owner:
            opened = [key for key, stack in waiting.items() if stack and key[1] == owner]
            if (
                len(opened) != 1
                or len(waiting[opened[0]]) != 1
                or not matched_motion(new["events"], waiting[opened[0]][0], a, owner)
            ):
                raise AssertionError("missing pre-health event")
            original = waiting[opened[0]].popleft()
            absorbed += original["shield"] - a["shield"]
            amount = original["hp"] - a["hp"]
            if amount:
                impacts.append((a["src"], amount))
                dead |= bool(a["dead"] and a["hp"] == 0)
    assert not any(k[1] == owner and len(v) for k, v in waiting.items())
    assert old["playerId"] == new["playerId"]
    record.append(new["hp"])
    change = [right - left for left, right in zip(record, record[1:])]
    lost = -sum(x for x in change if x < 0)
    restored = sum(x for x in change if x > 0)
    diff = new["taken"] - old["taken"] - absorbed - lost
    extra = max(0, diff) if dead else 0.0
    return (
        dict(
            loss=lost, heal=restored, shield=absorbed, overflow=extra, unresolved=abs(diff - extra)
        ),
        impacts,
        hits,
        sorted({i for i, _, lethal in hits if lethal and i in kills}),
    )


def objects(s):
    for j, key in enumerate(s["objectNames"]):
        dx, dy, valid, active, popup, door = s["objects"][j * 6 : j * 6 + 6]
        if active and valid:
            yield key, bool(popup), bool(door)


def live(s):
    return bool(s["map"] and s["hp"] > 0 and not s["blocked"] and s["dt"] > 0)
