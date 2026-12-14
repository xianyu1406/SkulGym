"""Deploy an observation-act-receipt loop without a game client or test-seed input."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from basech import *
from grade import mask
from brain import make_runner
from control55 import PUBLIC


def minimal(s, scope="room"):
    names = set(PUBLIC)
    names.update(
        "ceiling shield room map chapter skull nextSkull difficulty rookie traits unityFrame held outcome damage skill1Ready skill1 skill2Ready skill2 hasLooseHead localSurface skill1Cd skill2Cd maxHp wallLeft wallRight".split()
    )
    if scope != "room":
        names.update(
            "stage path node bossKills kills revives dialogue bones quartz essence hasEssence essenceReady essenceCd looseX looseY enemyBoxes enemyAction enemyShields evasion hasEvasion invulnerability actorDt pressed released".split()
        )
    return {k: s[k] for k in sorted(names) if k in s}


class SkulAgent:
    """No model updates between samples. Stop on any non-empty terminal."""

    def __init__(self, arm=None, scope=None, rooms=1, limit=3800):
        if not __debug__:
            raise RuntimeError("Assertions must be enabled")
        self.meta = read(ROOT / "policy.json") if (ROOT / "policy.json").exists() else {}
        self.arm = arm or self.meta.get("arm")
        if not self.arm:
            raise ValueError("policy name")
        if (ROOT / "digests.json").exists():
            verify(read(ROOT / "digests.json"))
        if scope is None:
            scope = self.meta.get("scope", "room")
        if scope not in ("room", "entry", "boss"):
            raise ValueError("scope")
        if rooms not in (1, 2) or limit < 1:
            raise ValueError("room count or limit")
        self.need = rooms
        self.limit = limit
        self.scope = scope
        self.engine = None
        self.state = None
        self.pending = None

    def reset(self, s):
        if self.engine and not self.state:
            raise RuntimeError("unfinished trial")
        v = minimal(s, self.scope)
        if self.scope == "room":
            self.engine = make_runner(self.arm, v, self.need, self.limit)
        else:
            from chapter import Director

            self.engine = Director(v, dict(arm=self.arm, entry=self.scope, panel="deployment"))
        self.state = None
        self.pending = None

    def act(self):
        if self.engine is None or self.pending is not None or self.state:
            raise RuntimeError("not ready for a new observation")
        decision, k = self.engine.select()
        self.pending = k
        return dict(key=k, mask=mask(k), decision=decision)

    def observe(self, s):
        if self.pending is None:
            raise RuntimeError("missing command")
        result, self.state = self.engine.tick(self.pending, minimal(s, self.scope))
        self.pending = None
        return result, self.state

    def summary(self):
        return self.engine.summary()


def verify_stream(meta, entries):
    agent = SkulAgent(meta["arm"], meta["scope"], meta.get("need", 1), meta.get("limit", 3800))
    i = choices = 0
    last = None
    for r in entries:
        if r["kind"] == "spawn":
            agent.reset(r["state"])
        elif r["kind"] == "decision":
            last = r
        elif r["kind"] == "frame":
            output = agent.act()
            assert output["key"] == r["key"], (i, output["key"], r["key"])
            if last:
                assert output["decision"] and all(
                    last.get(k) == output["decision"].get(k)
                    for k in ("t", "code", "task", "nav", "slot")
                )
                choices += 1
                last = None
            else:
                assert output["decision"] is None
            record, stop = agent.observe(r["state"])
            for k in ("ledger", "hits", "loss", "heal", "deaths", "arrived", "level"):
                assert record.get(k) == r.get(k), (i, k)
            i += 1
    if not meta.get("excerpt"):
        assert agent.state == meta["status"]
    return i, choices


if __name__ == "__main__":
    for row in stream(ROOT / "examples.jsonl.gz"):
        print(row["meta"], verify_stream(row["meta"], row["sample"]))
