"""Causally bind non-hostile practice fixtures after a cleared wave.
The authoritative telemetry and damage ledger retain every instance."""

from progress55 import Wave, available
from basech import entities, obj


class Disposition(Wave):
    def __init__(self):
        super().__init__()
        self.fixture_ids = set()
        self.confirmed_zero = None
        self.ignored = False
        self.hostile = set()
        self.neutral_at = None
        self.quiet_since = {}
        self.props = set()
        self.props_at = None
        self.nonstationary = set()
        self.prior_foe = False
        self.rewarded = None
        self.hazard_poses = {}
        self.excluded = set()
        self.devices = set()
        self.device_clear = None

    def observe(self, s, t, claimed=False):
        if not s["cleared"]:
            self.props.clear()
            self.rewarded = None
            self.props_at = None
            self.confirmed_zero = None
            self.fixture_ids.clear()
        if s["cleared"] and s["enemyCount"] == 0:
            self.confirmed_zero = t
        actors = entities(s)
        for e in s.get("events", ()):
            if e.get("dst") == s["playerId"] and e["kind"] in ("health", "prehp"):
                self.hostile.add(e.get("src"))
        active_ids = {r["uid"] for r in actors}
        # A non-targetable stationary device can remain hazardous after
        # the authoritative wave ends. It stays in observations and defense.
        for r in actors:
            uid = r["uid"]
            if r["kind"] != "Unspecified" or uid in self.excluded:
                continue
            ref = self.quiet_since.setdefault(uid, (r["x"], r["y"], t))
            if (
                r["width"] > 0.001
                or r["height"] > 0.001
                or r["maxhp"] != r["hp"]
                or abs(r["vx"]) + abs(r["vy"]) > 0.02
                or abs(r["x"] - ref[0]) + abs(r["y"] - ref[1]) > 0.06
            ):
                self.excluded.add(uid)
                self.devices.discard(uid)
                continue
            cues = self.hazard_poses.setdefault(uid, set())
            cues.add(r["clip"])
            if {"Attack_Ready", "Attack", "Return"} <= cues and t - ref[2] > 110:
                self.devices.add(uid)
        if not s["cleared"]:
            self.device_clear = None
        if (
            self.prior_foe
            and s["cleared"]
            and self.devices
            and active_ids
            and len(active_ids) == s["enemyCount"]
            and active_ids & self.devices
        ):
            offers = list(obj(s))
            doors = any(q["gate"] and available(q) for q in offers)
            award = any("/MapReward/" in q["name"] and available(q) for q in offers)
            if doors and claimed:
                for r in actors:
                    if (
                        r["kind"] == "Unspecified"
                        and r["hp"] == r["maxhp"] == 3000.0
                        and r["clip"] in ("Idle", "Intro", "")
                    ):
                        self.fixture_ids.add(r["uid"])
            if (
                active_ids <= (self.devices | self.fixture_ids)
                and not self.fixture_ids & self.hostile
            ):
                before = self.kind
                self.device_clear = self.device_clear if self.device_clear is not None else t
                self.kind = "reward" if award else "gate" if doors else "quiet"
                if award or doors:
                    self.confirmed = self.device_clear
                self.ignored = False
                self.last_count = s["enemyCount"]
                return self.kind != before
        # Background destructibles may be listed from the very start.
        # Never claim the raw actor count reached zero in that case.
        for r in actors:
            key = r["uid"]
            if r["kind"] != "Unspecified" and not s["cleared"] and r["maxhp"] > 1:
                self.prior_foe = True
            if r["kind"] != "Unspecified":
                continue
            first = self.quiet_since.setdefault(key, (r["x"], r["y"], t))
            if (
                max(abs(r["x"] - first[0]), abs(r["y"] - first[1])) > 0.045
                or r["clip"]
                or r["age"]
                or abs(r["vx"]) + abs(r["vy"]) > 0.02
                or r["maxhp"] <= 1
                or r["hp"] != r["maxhp"]
            ):
                self.nonstationary.add(key)
        if (
            actors
            and len(active_ids) == s["enemyCount"]
            and self.prior_foe
            and s["cleared"]
            and active_ids.isdisjoint(self.hostile | self.nonstationary)
            and all(
                r["kind"] == "Unspecified" and t - self.quiet_since[r["uid"]][2] >= 180
                for r in actors
            )
            and not any(q["src"] in active_ids for q in s["orbs"])
        ):
            offers = list(obj(s))
            reward = any("/MapReward/" in q["name"] and available(q) for q in offers)
            gate = any(q["gate"] and available(q) for q in offers)
            if reward and self.rewarded is None:
                self.props = set(active_ids)
                self.rewarded = t
            if self.rewarded is not None and self.props == active_ids and t - self.rewarded >= 9:
                if self.props_at is None:
                    self.props_at = t
                prior = self.kind
                self.ignored = True
                self.kind = "reward" if reward else "gate" if gate else "quiet"
                self.confirmed = self.props_at
                self.last_count = s["enemyCount"]
                return self.kind != prior
        # The exit may spawn a separate set of training objects while
        # the original background objects remain. Keep those identities apart.
        if (
            self.props_at is not None
            and self.props
            and self.props <= active_ids
            and s["cleared"]
            and claimed
            and len(active_ids) == s["enemyCount"]
            and not self.props & self.nonstationary
            and active_ids.isdisjoint(self.hostile)
            and not any(o["src"] in active_ids for o in s["orbs"])
            and any(q["gate"] and available(q) for q in obj(s))
        ):
            additions = [r for r in actors if r["uid"] not in self.props]
            for r in additions:
                if (
                    r["kind"] == "Unspecified"
                    and r["maxhp"] == 3000
                    and r["hp"] == 3000
                    and self.quiet_since[r["uid"]][2] >= self.props_at
                    and r["clip"] in ("", "Idle", "Intro")
                ):
                    self.fixture_ids.add(r["uid"])
            if additions and all(
                v["uid"] in self.fixture_ids
                and v["kind"] == "Unspecified"
                and v["maxhp"] == 3000
                and not any(x in v["clip"].lower() for x in ("attack", "cast", "tackle", "dash"))
                for v in additions
            ):
                old = self.kind
                self.kind = "gate"
                self.ignored = True
                self.confirmed = self.props_at
                self.last_count = s["enemyCount"]
                return old != self.kind
        if self.props and (
            active_ids != self.props or self.props & self.hostile or self.props & self.nonstationary
        ):
            self.props.clear()
            self.props_at = None
            self.rewarded = None
        if (
            actors
            and self.confirmed_zero is not None
            and s["cleared"]
            and claimed
            and any(o["gate"] and available(o) for o in obj(s))
        ):
            for r in actors:
                if (
                    r["uid"] not in self.hostile
                    and r["kind"] == "Unspecified"
                    and r["maxhp"] == 3000.0
                    and r["hp"] == r["maxhp"]
                    and r["clip"] in ("Intro", "Idle", "")
                ):
                    self.fixture_ids.add(r["uid"])
            valid = (
                len(active_ids) == s["enemyCount"]
                and active_ids <= self.fixture_ids
                and active_ids.isdisjoint(self.hostile)
                and all(
                    r["kind"] == "Unspecified"
                    and r["maxhp"] == 3000.0
                    and not any(
                        key in r["clip"].lower() for key in ("attack", "cast", "tackle", "dash")
                    )
                    for r in actors
                )
            )
            if valid:
                self.ignored = True
                if self.neutral_at is None:
                    self.neutral_at = t
                return super().observe(
                    s
                    | dict(
                        enemyCount=0, enemyIds=[], enemyNames=[], enemies=[], enemyMotionClips=[]
                    ),
                    t,
                    claimed,
                )
        self.ignored = False
        return super().observe(s, t, claimed)
