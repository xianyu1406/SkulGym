"""Standard-library verifier. Input consists only of recorded native events and
displayed equipment. No imports from the controller or its derived event ledger."""

from collections import defaultdict, Counter


def linked_additional(old, after, book, event):
    """Join independent receipts only after a verified named projectile.
    A status tag, without a unique parent and physical HP conservation,
    cannot claim a kill."""
    if not book or (event["tag"], event["key"], event["shot"]) != ("Status", "Additional", 0):
        return
    link = book[-1]
    if (
        link["kind"] != "Quintessence"
        or not link.get("activation")
        or link["item"] != old.get("essence")
        or link["item"] != after.get("essence")
        or not event["move"]
        or (link["src"], link["move"], link["target"])
        != (event["src"], event["move"], event["dst"])
        or event["dst"] not in old.get("enemyIds", ())
    ):
        return
    log = [e for e in after["events"] if (e["src"], e["dst"]) == (event["src"], event["dst"])]
    if len(log) != 8 or any(
        q["unity"] != old["unityFrame"] or q["clip"] != event["clip"] or q["move"] != event["move"]
        for q in log
    ):
        return
    ids = [q["id"] for q in log]
    if sorted(set(ids)) != ids or ids[2] != link["event"] or ids[6] != event["id"]:
        return
    shot = log[2]["shot"]
    if not shot:
        return
    projectiles = [p for p in old.get("orbs", ()) if p["id"] == shot]
    if (
        len(projectiles) != 1
        or projectiles[0]["src"] != link["src"]
        or projectiles[0]["name"].partition("(")[0] != link["item"]
    ):
        return
    before, child = log[:3], log[3:]
    if [(r["kind"], r["key"], r["tag"], r["shot"]) for r in before] != [
        (a, "Projectile", "Quintessence", shot) for a in ("try", "prehp", "health")
    ]:
        return
    if [(r["kind"], r["key"], r["tag"], r["shot"]) for r in child] != [
        (a, "Additional", "Status", 0) for a in ("attempt", "try", "prehp", "health", "after")
    ]:
        return
    mid = link["left"]
    if not (
        mid > 0 and all(r["hp"] == mid for r in log[2:6]) and child[-1]["hp"] == child[-2]["hp"]
    ):
        return
    if any(
        abs(before_hp - receipt["hp"] - receipt["amount"]) >= 0.0001
        for before_hp, receipt in ((log[1]["hp"], log[2]), (mid, event))
    ):
        return
    return link


class Accounting:
    def __init__(self):
        self.activations = {}
        self.unit = {}
        self.totals = Counter()
        self.seen = set()
        self.records = []
        self.collisions = []
        self.phase = {}
        self.suspect = set()
        self.invocation = None

    def indirect_melee(self, old, new, t, mask):
        # Independent state machine for an unnamed melee summon. Evidence
        # requires a wire-confirmed activation, ordered motion boundary and
        # one complete, uniquely matching cast-to-target chain.
        state = self.invocation
        issued = (
            new.get("pressed", 0) & 1024 or new.get("essenceCd", 0) > old.get("essenceCd", 0) + 0.5
        )
        same = (
            old.get("essence") == new.get("essence") == "ManaGolem"
            and new.get("hasEssence")
            and new["playerId"] == old["playerId"]
            and new["room"] == old["room"]
            and new["essenceCd"] > 0
        )
        if issued or not same:
            self.invocation = state = None
        if not same:
            return {}
        log = new["events"]
        if (
            issued
            and mask == new.get("held") == 1024
            and new.get("pressed", 0) & 1024
            and old["essenceCd"] <= 0.001
            and new["essenceCd"] > 0.9
        ):
            rows = [
                e
                for e in log
                if (e["kind"], e["key"], e["clip"], e["tag"]) == ("start", "[0]", "Intro", "Skill")
            ]
            if len(rows) == 1 and rows[0]["move"] == rows[0]["id"]:
                e = rows[0]
                state = self.invocation = dict(owner=e["src"], at=t, head=e["id"], body=0)
        if state is None:
            return {}
        unit = state["owner"]
        if unit in (0, new["playerId"]) or unit in new["enemyIds"] or unit in old["enemyIds"]:
            self.invocation = None
            return {}
        events = [z for z in log if z["src"] == unit]
        ids = [k["id"] for k in events]
        if ids != sorted(set(ids)) or any(q["unity"] != old["unityFrame"] for q in events):
            self.invocation = None
            return {}
        edges = [
            (u["kind"], u["key"], u["clip"], u["move"], u["id"])
            for u in events
            if u["kind"] in ("start", "end") and u["id"] != state["head"]
        ]
        if edges:
            if (
                len(edges) == 2
                and not state["body"]
                and edges[0][:4] == ("end", "[0]", "Intro", state["head"])
                and edges[1][:3] == ("start", "[1]", "Attack")
                and edges[1][3] == edges[1][4]
            ):
                state["body"] = edges[1][3]
            else:
                self.invocation = None
                return {}
        if not state["body"]:
            return {}
        chain = [e for e in events if e["move"] == state["body"] and e["clip"] == "Attack"]
        casts = [
            j for j, e in enumerate(chain) if (e["kind"], e["key"]) == ("cast", "SweepAttack2")
        ]
        if len(casts) != 1:
            return {}
        targets = defaultdict(list)
        for e in chain[casts[0] + 1 :]:
            if e["dst"] in old["enemyIds"] and e["kind"] in ("try", "prehp", "health"):
                targets[e["dst"]].append(e)
        return {
            seq[2]["id"]: state["at"]
            for seq in targets.values()
            if [u["kind"] for u in seq] == ["try", "prehp", "health"]
            and all((u["tag"], u["key"], u["shot"]) == ("Quintessence", "Melee", 0) for u in seq)
        }

    def step(self, old, new, frame, mask):
        actor = old["playerId"]
        eq = new.get("essence")
        if mask & 1024 and new["held"] & 1024 and eq and new["essenceCd"] > old.get("essenceCd", 0):
            self.activations[eq] = frame
        callbacks = new["events"]
        borrowed = (
            self.indirect_melee(old, new, frame, mask)
            if eq == "ManaGolem" or self.invocation
            else {}
        )
        if not callbacks:
            return [], set(), []
        fires = {
            u["src"]: u["key"].split("(")[0]
            for u in callbacks
            if u["kind"] in ("start", "fire", "cast")
            and u["src"] != actor
            and u["key"] not in ("Motion", "[0]", "")
        }
        for source, item in fires.items():
            if item == eq and item in self.activations:
                self.unit[source] = ("Quintessence", item, self.activations[item])
            if item in new.get("items", []):
                self.unit[source] = ("Item", item, frame)
        dead = {
            u["src"] for u in callbacks if u["kind"] == "death" and u["dead"] and u["src"] != actor
        }
        result = []
        issues = []
        health = defaultdict(list)
        for k, u in enumerate(callbacks):
            if u["kind"] in ("prehp", "health") and u["dst"] != actor and u["hp"] is not None:
                health[u["dst"]].append(u)
        for target, chain in health.items():
            # Attribute each health interval to its innermost still open
            # cause. Never count a nested receipt in the outer callback.
            active = []
            diff = Counter()
            final = {}
            prev = chain[0]["hp"]
            for q in chain:
                now = q["hp"]
                if active and prev > now:
                    owner = active[-1]["id"]
                    diff[owner] += prev - now
                    final[owner] = now
                prev = now
                if q["kind"] == "prehp":
                    active.append(q)
                    continue
                if not active or any(q[k] != active[-1][k] for k in ("src", "move", "shot")):
                    if q["src"] == actor or q["src"] in self.unit:
                        issues.append((q["id"], "pair"))
                    active.clear()
                    continue
                opening = active.pop()
                amount = diff[opening["id"]]
                if amount <= 0 or q["amount"] <= 0:
                    continue
                uid = q["src"]
                kind = "unassigned"
                label = None
                cast = None
                signature = (new["unityFrame"], q["id"], target, uid)
                if signature in self.seen:
                    continue
                self.seen.add(signature)
                if uid == actor:
                    kind = "Item" if q["tag"] == "Item" else "direct"
                elif q["id"] in borrowed:
                    kind, label, cast = "Quintessence", "ManaGolem", borrowed[q["id"]]
                elif uid in self.unit:
                    source, name, t = self.unit[uid]
                    if q["tag"] == source and (name in self.activations or name in new["items"]):
                        kind, label, cast = source, name, t
                parent = linked_additional(old, new, result, q) if kind == "unassigned" else None
                if parent:
                    kind, label, cast = "linked_status", parent["item"], parent["activation"]
                entry = dict(
                    t=frame,
                    src=uid,
                    target=target,
                    damage=amount,
                    left=final[opening["id"]],
                    kind=kind,
                    item=label,
                    event=q["id"],
                    move=q["move"],
                    activation=cast,
                    dead=target in dead,
                )
                if parent:
                    entry["parent_event"] = parent["event"]
                self.totals[kind] += amount
                if entry["dead"] or kind not in ("direct", "Item"):
                    self.records.append(entry)
                result.append(entry)
            if any(q["src"] == actor or q["src"] in self.unit for q in active):
                issues.append((target, "unterminated"))
        return result, dead, issues


def ending_evidence(room, prior, t):
    # Actor-level defeat and evidence to leave are different tests. This
    # is scoped to the two-stage transformation; normal wave logic stays strict.
    first = [a for a in room["actors"] if a["name"] in ("LeianaShortHair", "LeianaLongHair")]
    last = [a for a in room["actors"] if a["name"] == "AwakenLeiana"]
    if len(first) != 2 or len(last) != 1 or len({a["name"] for a in first}) != 2:
        return
    fell = [a for a in first if a["killed"] and a.get("hp_zero") == a["killed"]]
    sleep = [a for a in first if a.get("awakened_at") and not a["killed"]]
    if len(fell) != 1 or len(sleep) != 1:
        return
    old = sleep[0]
    target = last[0]
    if not target["killed"] or target.get("hp_zero") != target["killed"]:
        return
    if not (
        room.get("boss_reward")
        and room.get("claim")
        and fell[0]["killed"]
        < old["awakened_at"]
        <= old["transform_until"]
        < target["start"]
        < target["killed"]
        <= room["boss_reward"]
        < room["claim"]
        < t
    ):
        return
    if not all(
        any(v[0] == q["killed"] and v[2] > v[1] for v in room.get("increments", ()))
        for q in [fell[0], target]
    ):
        return
    if prior["enemyCount"] != len(prior["enemyIds"]) or set(prior["enemyIds"]) - {old["uid"]}:
        return
    if old.get("revived_after_change") or any(prior["enemyMotionClips"]):
        return
    return dict(
        first=fell[0]["killed"],
        final=target["killed"],
        old_id=old["uid"],
        chest=room["claim"],
        native_clear=prior["cleared"],
        count=prior["enemyCount"],
    )
