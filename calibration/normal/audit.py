"""Normal-route independent receipts. Does not import the controller or the simulator.
Uses only existing recorded inputs, observable state, and official outcome events.
"""

import argparse, csv, gzip, hashlib, io, json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collections import Counter, defaultdict, deque
from independent import Archive, button, objects, digest, health
from invoice import shown, changes
from swap_proof import SwapProof
from outledger import adjusted
from reconcile import Accounting, ending_evidence

STAGES = ["Chapter" + str(i) for i in range(1, 6)]


def proportional_reset(old, new):
    # A pure one-frame rescaling immediately after the verified swap.
    # Accept only the observed round-up rule, with no combat or input.
    high = old["maxHp"]
    low = new["maxHp"]
    return bool(
        0 < low < high
        and 0 < new["hp"] < old["hp"] < high
        and new["hp"] <= low
        and new["hp"] == math.ceil(old["hp"] * low / high)
        and old["held"] == 4096
        and old["pressed"] & 4096
        and not new["held"]
        and not new["pressed"]
        and not old["events"]
        and not new["events"]
        and not old["blocked"]
        and not new["blocked"]
        and old["essence"] == new["essence"]
        and len(new["items"]) == 9
        and old["items"] == new["items"]
        and old["gold"] == new["gold"]
        and old["playerId"] == new["playerId"]
        and old["room"] == new["room"]
        and old["taken"] == new["taken"]
    )


def physical(s):
    return bool(
        s["playerId"]
        and s["room"]
        and s["chapter"]
        and s["map"]
        and s["skull"] == "Skul"
        and s["hp"] > 0
    )


def control(s):
    return physical(s) and not s["blocked"] and not s["dialogue"] and s["dt"] > 0.016


def open_ok(s, seed):
    return (
        physical(s)
        and s["chapter"] == "Chapter1"
        and s["map"].split("(")[0] == "Entry"
        and s["frame"] == 0
        and s["room"] == 1
        and s["stage"] == s["path"] == 0
        and s["node"] in (0, 1)
        and s["seed"] == seed
        and s["hp"] == s["maxHp"] == 100
        and s["skull"] == "Skul"
        and not s["items"]
        and not s["nextSkull"]
        and not s["rookie"]
        and s["difficulty"] == -1
        and len(s["traits"]) == 12
        and not any(s["traits"])
        and not s.get("essence")
        and all(
            s[x] == 0
            for x in ("damage", "taken", "kills", "bossKills", "gold", "revives", "shield")
        )
    )


def resources(s):
    return {
        k: s.get(k)
        for k in (
            "hp",
            "maxHp",
            "items",
            "gold",
            "shield",
            "essence",
            "bones",
            "quartz",
            "revives",
            "skull",
            "playerId",
        )
    }


def breaks_barrier(prior, s, balance, plus, minus, spent, mask):
    """A specific equipped form changes on the tick a real barrier is exhausted.
    Confirm the event via paired shield receipts, not a string suffix alone.
    """
    if (
        not spent
        and prior["gold"] == s["gold"]
        and not mask & 2048
        and minus == ["ElderEntsGratitude"]
        and plus == ["ElderEntsGratitude_2"]
        and prior["essence"] == s["essence"]
        and prior["room"] == s["room"]
        and prior["playerId"] == s["playerId"]
        and prior["shield"] > 0
        and s["shield"] <= 0.0001
        and abs(prior["shield"] - balance["shield"]) < 0.0001
        and len(s["items"]) == len(prior["items"])
        and all(
            new == old or (old == minus[0] and new == plus[0])
            for old, new in zip(prior["items"], s["items"], strict=True)
        )
    ):
        return True
    return False


def layered_receipt(prior, s, balance, plus, minus, spent, mask, pulses, inventory):
    """Trace the original 50-point barrier separately when another barrier
    still exists. Every point lost by that layer must have a paired debit."""
    if not (
        plus == ["ElderEntsGratitude_2"]
        and minus == ["ElderEntsGratitude"]
        and not spent
        and prior["gold"] == s["gold"]
        and not mask & (2048 | 4096 | 8192)
        and prior["room"] == s["room"]
        and prior["playerId"] == s["playerId"]
        and prior["essence"] == s["essence"]
        and s["shield"] > 0
        and balance["shield"] > 0
        and balance["loss"] > 0
        and abs(prior["shield"] - s["shield"] - balance["shield"]) < 0.0001
        and abs(s["taken"] - prior["taken"] - balance["loss"] - balance["shield"]) < 0.0001
        and [plus[0] if q == minus[0] else q for q in prior["items"]] == s["items"]
    ):
        return
    bought = [v for v in inventory if v.get("added") == minus and v.get("confirmation")]
    if len(bought) != 1:
        return
    start = bought[0]["t"]
    seq = [p for p in pulses if p[0] >= start]
    if (
        len(seq) < 3
        or seq[0][0] != start
        or seq[0][2:4] != (0.0, 50.0)
        or seq[0][6]
        or seq[-1][3] != s["shield"]
    ):
        return
    remaining = 50.0
    overlay = 0.0
    grants = []
    for j, p in enumerate(seq):
        if p[9] != s["playerId"] or (j < len(seq) - 1 and minus[0] not in p[7]):
            return
        if j == 0:
            continue
        if abs(p[2] - remaining - overlay) > 0.0001 or remaining <= 0:
            return
        if p[3] > p[2]:
            if overlay or p[3] - p[2] != 10.0 or p[6] or p[8]:
                return
            evidence = [
                v
                for v in inventory
                if v.get("confirmation")
                and 0 <= p[0] - v["t"] <= 2
                and v.get("added")
                and all(q in p[7] for q in v["added"])
            ]
            if len(evidence) != 1:
                return
            overlay += 10.0
            grants.append(dict(at=p[0], amount=10.0, confirmed_gear=evidence[0]["t"]))
        else:
            if p[6] <= 0 or abs(p[2] - p[3] - p[6]) > 0.0001:
                return
            remaining -= p[6]
    if abs(remaining) > 0.0001 or abs(overlay - s["shield"]) > 0.0001 or not grants:
        return
    return dict(
        granted=start,
        amount=50.0,
        absorbed=sum(p[6] for p in seq),
        extra=grants,
        debits=[(p[0], p[6]) for p in seq if p[6]],
        residual=overlay,
    )


def measured_expiry(pulses, start, stop, a, b):
    """A disappearing unspent timed shield during transition requires a
    separate matched lifetime from this same run and full balance closure."""
    if (a, b) != (30.0, 0.0):
        return
    changes = [j for j, p in enumerate(pulses) if start <= p[0] <= stop]
    if len(changes) != 1 or changes[0] < 3:
        return
    j = changes[0]
    drop = pulses[j]
    give = pulses[j - 1]
    if drop[2:4] != (a, b) or drop[4] or not drop[5] or drop[6] or drop[8] or not drop[9]:
        return
    if give[2:4] != (0.0, a) or give[9] != drop[9] or give[6] or give[0] >= start:
        return
    elapsed = drop[1] - give[1]
    if abs(elapsed - 60.0) >= 0.045:
        return
    for k, initial in enumerate(pulses[: j - 1]):
        if initial[2:4] != (0.0, a) or initial[6] or initial[9] != drop[9]:
            continue
        before = a
        for event in pulses[k + 1 : j - 1]:
            if before != event[2] or event[3] >= before or event[9] != drop[9]:
                break
            if event[3] == 0 and event[6] == 0 and not event[4]:
                life = event[1] - initial[1]
                if abs(life - 60.0) < 0.045 and abs(life - elapsed) < 0.045:
                    return dict(
                        gain=give[0],
                        expire=drop[0],
                        duration=elapsed,
                        witness=[initial[0], event[0]],
                        prior_duration=life,
                        prior_residue=before,
                        explanation="observed timed expiry, no HP loss or purchase; provider not assumed",
                    )
                break
            if event[6] <= 0 or abs(event[6] - (event[2] - event[3])) > 0.0001:
                break
            before = event[3]
    return


def barrier_receipt(pulses, start, stop, a, b):
    """Retrospective measurement only. Three contiguous periods of the same
    change must be observed. If part of that evidence comes after the gate,
    require the pulse to have no action, no combat, and the same causal item
    candidates throughout. Never export this information to the controller.
    """
    during = [e for e in pulses if start <= e[0] <= stop]
    if len(during) != 1 or b <= a or b - a != 10:
        return None
    p = during[0]
    if p[2:4] != (a, b) or p[4] or not p[5] or p[6]:
        return None
    events = [x for x in pulses if x[2:4] == (a, b) and not x[6]]
    pos = events.index(p)
    # Prefer the pre-transition test used in n10. If fewer than 3
    # periods have occurred, require a continuous, equally long sequence.
    # A full barrier may preclude an earlier visible pulse. Examine only
    # contiguous four-receipt windows which actually include this transition.
    # Never bridge a missing pulse, infer an unobserved gain or vary tolerance.
    for lo in range(max(0, pos - 3), min(pos + 1, len(events) - 3)):
        w = events[lo : lo + 4]
        periods = [y[1] - x[1] for x, y in zip(w, w[1:])]
        if any(abs(t - 60) >= 0.045 for t in periods):
            continue
        retro = w[-1][0] > stop
        if retro:
            shared = set(w[0][7]).intersection(*(q[7] for q in w[1:]))
            if not shared or p[8] or any(q[9] != p[9] for q in w) or not p[9]:
                continue
        return dict(
            at=p[0], gains=b - a, intervals=periods, anchors=[q[0] for q in w], retrospective=retro
        )
    return None


class Measured:
    """Read-only sequential stream. Hash compressed bytes used for acceptance."""

    def __init__(self, stream):
        self.reader = stream
        self.sha = hashlib.sha256()

    def read(self, n=-1):
        data = self.reader.read(n)
        self.sha.update(data)
        return data


def from_archive(arc, path, ticket):
    with arc.open(path) as f:
        return check(f, ticket)


def check(raw, ticket):
    compressed = Measured(io.BytesIO(raw) if isinstance(raw, (bytes, bytearray)) else raw)
    prior = None
    actor = None
    verdict = None
    phase = None
    before = None
    gate = None
    visited = []
    entries = []
    debits = []
    warnings = []
    actions = Counter()
    hp = Counter()
    index = 0
    seq = 0
    intent = None
    commands = 0
    events = []
    receipts = deque()
    swaps = SwapProof()
    alive = {}
    cleared = []
    resources_log = []
    unique = set()
    boss_tokens = []
    engaged = Counter()
    named = defaultdict(Counter)
    anchors = {}
    displays = set()
    unsafe_displays = set()
    nonstatic = set()
    taken_rewards = {}
    certified = {}
    shield_events = []
    pending_barriers = []
    elapsed = 0.0
    book = Accounting()
    cap_events = []
    device_clips = defaultdict(set)
    solid = set()

    def issue(description):
        if len(warnings) < 60:
            warnings.append([index, description])

    def enter(s):
        if not entries or entries[-1]["chapter"] != s["chapter"]:
            if len(entries) >= len(STAGES) or s["chapter"] != STAGES[len(entries)]:
                issue("chapter order")
            entries.append(dict(t=index, chapter=s["chapter"], hp=s["hp"], ready=None))
        v = dict(
            chapter=s["chapter"],
            room=s["room"],
            name=s["map"],
            first=index,
            zero=None,
            start=resources(s),
            output=0.0,
            count=0,
            damage=0.0,
            heal=0.0,
            shield=0.0,
            last=None,
            door=None,
            actors=[],
            boss_counter=s["bossKills"],
            after=None,
        )
        visited.append(v)
        return v

    def see(s, current):
        if s["cleared"] and not s["enemyCount"] and current["zero"] is None:
            current["zero"] = index
        for j, (uid, name) in enumerate(zip(s["enemyIds"], s["enemyNames"], strict=True)):
            key = (current["room"], uid)
            life, cap = s["enemies"][13 * j + 4 : 13 * j + 6]
            if name == "Unspecified":
                dx, dy, vx, vy = s["enemies"][13 * j : 13 * j + 4]
                px = s["x"] + dx
                py = s["y"] + dy
                if (
                    key not in anchors
                    and cap == life == 3000
                    and (s["enemyMotionClips"][j] or "") in ("", "Idle", "Intro")
                ):
                    displays.add(key)
                if any(
                    q in (s["enemyMotionClips"][j] or "").lower()
                    for q in ("attack", "cast", "tackle", "dash")
                ):
                    unsafe_displays.add(key)
                x0, y0, at = anchors.setdefault(key, (px, py, index))
                device_clips[key].add(s["enemyMotionClips"][j] or "")
                if (
                    abs(x0 - px) + abs(y0 - py) > 0.065
                    or abs(vx) + abs(vy) > 0.02
                    or life != cap
                    or max(s["enemies"][j * 13 + 8 : j * 13 + 10]) > 0.001
                ):
                    solid.add(key)
                if (
                    abs(px - x0) > 0.05
                    or abs(py - y0) > 0.05
                    or abs(vx) + abs(vy) > 0.02
                    or s["enemyMotionClips"][j]
                    or s["enemies"][13 * j + 10]
                    or life != cap
                    or cap <= 1
                ):
                    nonstatic.add(key)
            if key not in alive:
                a = dict(
                    uid=uid,
                    name=name,
                    maxhp=cap,
                    start=index,
                    hp=life,
                    min=life,
                    last=index,
                    killed=None,
                    attributed=0.0,
                    net=0.0,
                    refills=[],
                    last_hit=None,
                    zero=None,
                )
                current["actors"].append(a)
                alive[key] = a
            a = alive[key]
            if name in ("LeianaShortHair", "LeianaLongHair") and (
                s["enemyMotionClips"][j] or ""
            ).startswith("Awaken"):
                a.setdefault("awakened_at", index)
                a["transform_until"] = index
            if name == "AwakenLeiana" or name.startswith("Leiana"):
                # A boss arena can be briefly empty before the introduction.
                # Preserve those earlier readings but never count them as a clear.
                if current["zero"] is not None:
                    current.setdefault("premature_zero", []).append(current["zero"])
                    current["zero"] = None
            if (
                a.get("transform_until")
                and index > a["transform_until"]
                and any(q["name"] == "AwakenLeiana" and q["killed"] for q in current["actors"])
            ):
                if (
                    s["enemyMotionClips"][j] not in ("", None, "Idle", "Dead")
                    or abs(a["hp"] - life) > 0.01
                ):
                    a["revived_after_change"] = index
            if a["name"] != name:
                issue("identity changed")
            a["last"] = index
            if life > a["hp"] + 0.01 and cap > 340:
                a["refills"].append([index, a["hp"], life])
            a["net"] += max(0, a["hp"] - life)
            a.update(hp=life, min=min(a["min"], life))

    for data in gzip.GzipFile(fileobj=compressed, mode="rb"):
        row = json.loads(data)
        kind = row["kind"]
        if kind == "spawn":
            assert prior is None
            s = row["state"]
            if not open_ok(s, ticket["seed"]):
                issue("opening")
            prior = s
            actor = s["playerId"]
            current = enter(s)
            see(s, current)
            continue
        if kind == "decision":
            assert prior and row["t"] == index
            commands += 1
            intent = row
            seq = 0
            continue
        assert kind == "frame" and prior is not None and intent is not None
        index += 1
        s = row["state"]
        k = row["key"]
        mask = button(k)
        elapsed += s["dt"]
        swaps.tick(index, prior, s, mask)
        if verdict:
            issue("input after game terminal")
        if prior["frame"] + 1 != s["frame"] or prior["unityFrame"] + 1 != s["unityFrame"]:
            issue("recording discontinuity")
        if not seq and k != intent["code"]:
            issue("wrong key")
        if seq:
            code = intent["code"]
            expected = code % 3 if code < 6 or 9 <= code <= 11 else 97 if code == 96 else 0
            if k != expected or seq > 3:
                issue("incorrect key release")
        if mask & 512 or mask & 3 == 3 or mask & 12 == 12:
            issue("illegal input")
        seq += 1
        if (
            s["difficulty"] != -1
            or s["rookie"]
            or any(s["traits"])
            or s.get("nextSkull")
            or s.get("skull") not in (None, "", "Skul")
            or s["revives"]
        ):
            issue("challenge constraint")
        if s["playerId"] != actor:
            issue("role changed")
        if s["chapter"] and s["chapter"] not in STAGES and not s["outcome"]:
            issue("out of range")
        native = (
            control(s)
            and control(prior)
            and prior["room"] == s["room"]
            and s["map"] == prior["map"]
        )
        if native and s["held"] != mask and not row["transition"]:
            issue("input mismatch")
        if native and mask in (1, 2) and s["held"] == mask and entries[-1]["ready"] is None:
            dx = (s["footX"] - prior["footX"]) * (1 if mask == 2 else -1)
            if dx > 0.025:
                entries[-1].update(ready=index, key=mask, dx=dx)
        if prior["enemyCount"]:
            for p in prior["orbs"]:
                nonstatic.add((prior["room"], p["src"]))
                unsafe_displays.add((prior["room"], p["src"]))
            for ev in prior["events"]:
                if ev.get("dst") == prior["playerId"]:
                    nonstatic.add((prior["room"], ev.get("src")))
                    unsafe_displays.add((prior["room"], ev.get("src")))
        if "BossChest" in (x.split("/")[0] for x in prior.get("objectNames", [])) and any(
            v.startswith("BossChest/") for v, _, _ in objects(prior)
        ):
            current.setdefault("boss_reward", index - 1)
        if mask == 2048 and s["held"] == mask:
            offers = list(objects(prior))
            opened = [v.split("/")[0] for v, w, j in offers if w]
            nearby = any(v.startswith(("BossGate/", "Elevator/")) for v, w, j in offers)
            if s["pressed"] & 2048:
                if "BossChest" in opened:
                    current["claim"] = index
                if prior["cleared"] and any("/MapReward/" in v and popup for v, popup, _ in offers):
                    taken_rewards[prior["room"]] = (index, set(prior["enemyIds"]))
                for item in shown(prior):
                    receipts.append((index, *item))
            portal = any(
                popup
                and (
                    door
                    or label.startswith(("BossGate/", "Elevator/"))
                    or (label.startswith("InteractionInvoker/") and nearby)
                )
                for label, popup, door in offers
            )
            events.append(dict(t=index, room=prior["room"], what=opened, door=portal))
            if portal:
                gate = dict(
                    t=index,
                    room=prior["room"],
                    state=resources(prior),
                    cleared=prior["cleared"],
                    offered=opened,
                )
                current["door"] = gate
                if (
                    prior["cleared"]
                    and prior["enemyCount"]
                    and current["count"] > 0
                    and prior["room"] in taken_rewards
                ):
                    actors = {(prior["room"], u) for u in prior["enemyIds"]}
                    residual = {
                        key
                        for key in actors
                        if key in anchors
                        and key not in solid
                        and index - anchors[key][2] >= 110
                        and {"Attack_Ready", "Attack", "Return"} <= device_clips[key]
                    }
                    benign = actors - residual
                    if (
                        residual
                        and len(actors) == prior["enemyCount"]
                        and benign <= displays
                        and not benign & unsafe_displays
                        and taken_rewards[prior["room"]][1] == {uid for room, uid in residual}
                    ):
                        certified[prior["room"]] = dict(at=index, unattackable=sorted(residual))
                        current["mechanisms_on_exit"] = certified[prior["room"]]
                finale = ending_evidence(current, prior, index)
                if finale:
                    current["transformation_release"] = finale
                if current["zero"] is None and prior["cleared"] and prior["room"] in taken_rewards:
                    # No synthetic zero. Require a genuine game clear, reward
                    # interaction and door, and prove static non-attacking
                    # props account for every remaining reported entity.
                    at, ids = taken_rewards[prior["room"]]
                    new_markers = set(prior["enemyIds"]) - ids
                    additions = {(prior["room"], actor_id) for actor_id in new_markers}
                    if (
                        at < index
                        and ids
                        and ids <= set(prior["enemyIds"])
                        and additions <= displays
                        and additions.isdisjoint(unsafe_displays)
                        and all(anchors[m][2] >= at for m in additions)
                        and len(ids) + len(new_markers) == prior["enemyCount"] > 0
                        and all(
                            (prior["room"], uid) in anchors
                            and (prior["room"], uid) not in nonstatic
                            and at - anchors[(prior["room"], uid)][2] >= 180
                            for uid in ids
                        )
                        and current["count"] > 0
                        and any(
                            a["name"] != "Unspecified" and a["killed"] for a in current["actors"]
                        )
                    ):
                        certified[prior["room"]] = dict(award=at, exit=index, retained=sorted(ids))
                        if new_markers:
                            certified[prior["room"]]["passive_displays"] = sorted(new_markers)
                        current["cleared_with_props"] = certified[prior["room"]]
        while receipts and index - receipts[0][0] > 4:
            receipts.popleft()
        if s["playerId"] == prior["playerId"]:
            balance, impacts, _, _ = health(prior, s)
            charge = 0.0
            comparative = row["ledger"]
            if (
                balance["loss"] > 0
                and not impacts
                and resources_log
                and resources_log[-1]["kind"] == "swap"
                and resources_log[-1]["t"] == index - 1
                and resources_log[-1]["confirmation"]
                and s["room"] == prior["room"]
                and s["items"] == prior["items"]
                and s["gold"] == prior["gold"]
                and (
                    s["maxHp"] == s["hp"] > 0
                    and prior["maxHp"] == prior["hp"] > s["hp"]
                    or (proportional_reset(prior, s) and not balance["shield"] and mask == 0)
                )
                and prior["taken"] == s["taken"]
                and not s["events"]
                and not balance["heal"]
                and balance["unresolved"] == balance["loss"] == prior["hp"] - s["hp"]
            ):
                charge = balance["loss"]
                resources_log[-1]["capacity_debit"] = dict(at=index, amount=charge, cap=s["maxHp"])
                balance.update(capacity_debit=charge, loss=0.0, unresolved=0.0)
                current["capacity_debit"] = current.get("capacity_debit", 0.0) + charge
                if prior["hp"] != prior["maxHp"]:
                    proof = resources_log[-1]["capacity_debit"]
                    proof.update(
                        before=prior["hp"],
                        after=s["hp"],
                        previous_capacity=prior["maxHp"],
                        basis="ceiling proportional adjustment",
                    )
                    historical = row["ledger"]
                    if (
                        "capacity_debit" not in historical
                        and not historical["contacts"]
                        and not historical["unmatched"]
                        and not historical["taken"]
                        and historical["damage"]
                        == historical["untied"]
                        == row["loss"]
                        == -historical["residual"]
                        == charge
                        and not historical["shield"]
                        and not historical["heal"]
                    ):
                        # Verify the legacy observation in its original units,
                        # then compare the decomposition without touching it.
                        proof["previously_unsplit"] = historical["damage"]
                        comparative = historical | dict(damage=0.0, capacity_debit=charge)
            if charge != comparative.get("capacity_debit", 0):
                issue("capacity debit disagreement")
            hp.update(balance)
            if balance["unresolved"] > 1.0e-5:
                issue("unbalanced health")
            for key in ("loss", "heal", "shield"):
                if abs(balance[key] - comparative[{"loss": "damage"}.get(key, key)]) > 1.0e-4:
                    issue("ledger disagreement")
            current["damage"] += balance["loss"]
            current["heal"] += balance["heal"]
            current["shield"] += balance["shield"]
            if s["maxHp"] != prior["maxHp"]:
                cap_events.append(
                    dict(
                        at=index,
                        before=prior["maxHp"],
                        after=s["maxHp"],
                        hp=[prior["hp"], s["hp"]],
                        wire=mask,
                        player=prior["playerId"] == s["playerId"],
                        combat=bool(s["events"]),
                        stationary=abs(prior["footX"] - s["footX"])
                        + abs(prior["footY"] - s["footY"])
                        < 0.001,
                        locked=bool(prior["blocked"] or s["blocked"]),
                    )
                )
            if s["shield"] != prior["shield"]:
                shield_events.append(
                    (
                        index,
                        elapsed,
                        prior["shield"],
                        s["shield"],
                        mask,
                        s["blocked"],
                        balance["shield"],
                        tuple(s["items"]),
                        bool(s["events"]),
                        s["playerId"],
                    )
                )
            if balance["loss"] or balance["heal"] or balance["shield"]:
                debits.append(
                    [
                        index,
                        prior["room"],
                        s["hp"],
                        balance["loss"],
                        balance["heal"],
                        balance["shield"],
                        balance["overflow"],
                        s["maxHp"],
                        bool(s["blocked"]),
                        mask,
                    ]
                )
            details, dead, errors = book.step(prior, s, index, mask)
            out = []
            for j in details:
                target = alive.get((current["room"], j["target"]))
                if target is not None and j["left"] == 0:
                    target["hp_zero"] = index
                    target["terminal_origin"] = j
                if j["kind"] != "unassigned":
                    out.append((j["target"], j["damage"], j["left"]))
            if errors:
                issue("unmatched outgoing contact")
            for uid, move, remain in out:
                a = alive.get((current["room"], uid))
                if not a:
                    continue
                a["attributed"] += move
                a["last_hit"] = index
                if remain == 0:
                    a["zero"] = index
                current["output"] += move
                if (
                    native
                    and index >= (entries[-1]["ready"] or float("inf"))
                    and a["maxhp"] > 1
                    and a["maxhp"] != 3000
                ):
                    entries[-1].setdefault(
                        "engaged",
                        dict(t=index, uid=uid, damage=move, room=current["room"], type=a["name"]),
                    )
            for uid in dead:
                key = (current["room"], uid)
                if key in alive and key not in unique:
                    a = alive[key]
                    a["killed"] = index
                    unique.add(key)
                    current["count"] += 1
            if s["bossKills"] != prior["bossKills"]:
                current.setdefault("increments", []).append(
                    [index, prior["bossKills"], s["bossKills"]]
                )
                boss_tokens.append(
                    [index, current["room"], s["chapter"], prior["bossKills"], s["bossKills"]]
                )
            if (
                s["items"] != prior["items"]
                or s["gold"] < prior["gold"]
                or s["essence"] != prior["essence"]
            ):
                plus, minus, spent = changes(prior, s)
                match = [
                    r
                    for r in receipts
                    if (r[2] == "gear" and r[1] in plus) or (not plus and spent and r[2] != "gear")
                ]
                ok = (
                    not minus
                    and len(plus) <= 1
                    and bool(match)
                    and (not spent or match[-1][0] == index)
                )
                exhausted = breaks_barrier(prior, s, balance, plus, minus, spent, mask)
                layers = layered_receipt(
                    prior, s, balance, plus, minus, spent, mask, shield_events, resources_log
                )
                exhausted = exhausted or layers is not None
                swap = swaps.confirm(index, prior, s, plus, minus, spent)
                if not ok and not exhausted and not swap:
                    issue("purchase or inventory not confirmed")
                if match:
                    receipts.remove(match[-1])
                resources_log.append(
                    dict(
                        t=index,
                        kind="barrier_exhausted"
                        if exhausted
                        else "swap"
                        if swap
                        else "transaction",
                        room=current["room"],
                        spent=spent,
                        added=plus,
                        removed=minus,
                        confirmation=layers or (swap if swap else match[-1] if match else None),
                    )
                )
        if s["outcome"]:
            verdict = s["outcome"]
        if physical(s) and s["room"] != current["room"]:
            if s["room"] != current["room"] + 1:
                issue("non-adjacent room")
            if not gate or gate["room"] != current["room"]:
                issue("unproved room transfer")
            if (
                current["output"] > 0
                and current["zero"] is None
                and current["room"] not in certified
                and not current.get("transformation_release")
                and any(a["maxhp"] > 0 and a["maxhp"] < 2999 for a in current["actors"])
            ):
                issue("no valid cleared observation")
            current.update(after=resources(s), last=index)
            if gate:
                pre = gate["state"]
                changes0 = {k: (p, resources(s)[k]) for k, p in pre.items() if resources(s)[k] != p}
                if changes0:
                    resources_log.append(
                        dict(t=index, room=current["room"], kind="transfer", updates=changes0)
                    )
                    between = [q for q in cap_events if gate["t"] <= q["at"] <= index]
                    stable = False
                    if (
                        len(between) == 1
                        and current.get("transformation_release")
                        and s["chapter"] != current["chapter"]
                        and "maxHp" in changes0
                        and set(changes0) <= {"hp", "maxHp", "shield"}
                    ):
                        item = between[0]
                        initial = pre["maxHp"]
                        closing = s["maxHp"]
                        reflow = math.ceil(pre["hp"] * closing / initial) if initial > 0 else -1
                        hseries = [q for q in debits if gate["t"] <= q[0] <= index]
                        stable = bool(
                            initial > 0
                            and closing > initial
                            and item["player"]
                            and item["before"] == initial
                            and item["after"] == closing
                            and item["hp"] == [pre["hp"], s["hp"]]
                            and item["wire"] in (0, 1, 2, 4096)
                            and not item["combat"]
                            and (item["stationary"] or item["locked"])
                            and abs(s["hp"] - reflow) < 0.0001
                            and all(q[0] == item["at"] and not q[3] for q in hseries)
                        )
                        if stable:
                            resources_log[-1]["cap_receipt"] = item | dict(
                                explanation="observed non-combat capacity change; proportional HP, no item, wallet or trait mutation. Passive source not assumed."
                            )
                    for key, (a, b) in changes0.items():
                        if stable and key in ("hp", "maxHp"):
                            continue
                        if key == "hp":
                            series = [h for h in debits if gate["t"] <= h[0] <= index]
                            if (
                                not series
                                or abs(sum(h[4] - h[3] for h in series) - (b - a)) > 0.0001
                                or any(not h[8] or h[9] for h in series)
                            ):
                                issue("transition hp")
                        elif key == "shield":
                            pending_barriers.append((resources_log[-1], gate["t"], index, a, b))
                        elif (
                            key == "bones"
                            and b > a
                            and any(
                                e["room"] == current["room"] and "Grave" in e["what"]
                                for e in events
                            )
                        ):
                            pass
                        else:
                            issue("transition " + key)
            gate = None
            receipts.clear()
            current = enter(s)
        if physical(s) and s["map"] == current["name"] and s["chapter"] == current["chapter"]:
            see(s, current)
        prior = s
    assert not compressed.read(1) and compressed.sha.hexdigest() == ticket["sha256"]
    assert index == ticket["frames"]
    for receipt, begin, end, a, b in pending_barriers:
        evidence = barrier_receipt(shield_events, begin, end, a, b)
        expired = measured_expiry(shield_events, begin, end, a, b)
        if evidence:
            receipt["periodic_barrier"] = evidence
        elif expired:
            receipt["timed_expiry"] = expired
        elif len(warnings) < 60:
            warnings.append([end, "transition shield"])
    warnings.sort(key=lambda w: w[0])
    if abs(100 + hp["heal"] - hp["loss"] - hp.get("capacity_debit", 0.0) - prior["hp"]) > 0.0001:
        issue("final health")
    current.update(after=resources(prior), last=index)
    return dict(
        id=ticket["id"],
        seed=ticket["seed"],
        label=ticket["status"],
        frames=index,
        decisions=commands,
        receipt=verdict,
        entries=entries,
        life=dict(hp),
        hp=prior["hp"],
        items=prior["items"],
        records=visited,
        interactions=events,
        transactions=resources_log,
        warnings=warnings,
        health=debits,
        counters=boss_tokens,
        indirect=book.records,
        credit=dict(book.totals),
        raw=ticket["sha256"],
    )


def inspect_group(arc, n):
    base = "reports-normal/"
    reg = base + "registration/" + n + ".json"
    spec = arc.read(reg)
    folder = base + "runs/" + n + "/"
    db = arc.read(folder + "session.json")
    assert db["lock"] == arc.hash(reg) and not spec["skip_story"] and spec["entry"] == "entry"
    assert db["version"] == "v1.09.02.3a3" and db["build"] == "20492693"
    for k in ("matched", "removed", "save_unchanged", "game_exited", "isolated"):
        assert db.get(k)
    for p, h in spec["files"].items():
        assert arc.hash(p) == h, p
    assert len(spec["plan"]) == len(db["trials"])
    report = []
    for i, (start, v) in enumerate(zip(spec["plan"], db["trials"], strict=True)):
        assert i == v["id"] and all(v[k] == x for k, x in start.items())
        if v["status"] != "technical":
            r = from_archive(arc, folder + v["file"], v)
        else:
            r = dict(id=i, seed=v["seed"], label="technical", warnings=[v.get("error")])
            # A caught error before the next decision can leave a completely
            # consecutive, readable prefix. Check it, retaining failure status.
            if (
                v.get("frames")
                and v.get("sha256")
                and v.get("recording", {}).get("state") == "paired"
            ):
                try:
                    prefix = from_archive(arc, folder + v["file"], v)
                except (AssertionError, EOFError, ValueError, KeyError, OSError) as exc:
                    r["warnings"].append(type(exc).__name__)
                else:
                    prefix["warnings"].append(
                        [v["frames"], v.get("error", "technical interruption")]
                    )
                    r = prefix
        print(
            n,
            i,
            r["label"],
            [a["chapter"] for a in r.get("entries", [])],
            len(r["warnings"]),
            r["warnings"][:2],
            flush=True,
        )
        report.append(r)
    return report


if __name__ == "__main__":
    assert __debug__
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--write", action="store_true")
    p.add_argument("--variant", default="audit")
    p.add_argument("--runs", nargs="+", required=True)
    args = p.parse_args()
    arc = Archive(args.root)
    for n in args.runs:
        rows = inspect_group(arc, n)
        assert args.variant.replace("-", "").isalnum()
        key = "reports-normal/results/" + n + "/" + args.variant + ".json"
        if args.write:
            out = args.root / key
            out.parent.mkdir(exist_ok=True, parents=True)
            with out.open("x", encoding="utf8") as f:
                json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
        else:
            assert rows == arc.read(key)
