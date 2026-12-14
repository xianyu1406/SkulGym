"""Independent modal transaction validation; depends only on public post-
and pre-states plus received input edges. Never trust the policy's UI claim."""

import re, math
from invoice import shown


def slug(s):
    return re.sub(r"[^a-z0-9]", "", s.casefold())


def indicated(s):
    rows = s.get("menuGraphics") or []
    coords = s.get("menuPoints") or []
    if s.get("menuReadFailure") or len(coords) != 2 * len(rows):
        return
    items = {slug(i): i for i in s["items"]}
    if len(items) != 9:
        return
    focus = s.get("menuFocus") or ""
    explicit = re.search(r"/ItemSelectPopup/Navigation/Item([1-9])$", focus)
    if explicit:
        validated = {}
        for row in rows:
            label, _, value = row.partition("|")
            result = re.search(r"/ItemSelectPopup/Navigation/Item([1-9])$", label)
            if not result:
                continue
            idx = int(result[1]) - 1
            observed = slug(value)
            slot = s["items"][idx]
            key = slug(slot)
            if observed == "dimlightdarkcite":
                observed = "dimlightdarkquartz"
            if observed.startswith("basiccaerleon") and key.startswith("basiccarleon"):
                observed = "basiccarleon" + observed[len("basiccaerleon") :]
            if observed in {key, "icon" + key, "item" + key, key + "icon"}:
                validated[label] = slot
        if len(set(validated.values())) < 5:
            return
        return validated.get(focus)
    if any("/ItemSelectPopup/" in line for line in rows):
        return
    where = {}
    pointers = []
    for j, text in enumerate(rows):
        label, _, art = text.partition("|")
        path = label.casefold()
        if re.search("hudcontainer|leftbottom|healthbar", path):
            continue
        here = tuple(coords[2 * j : 2 * j + 2])
        if not all(math.isfinite(v) for v in here):
            return
        token = slug(art)
        candidate = [items[b] for b in items if token in {b, "icon" + b, "item" + b, b + "icon"}]
        if len(candidate) == 1:
            name = candidate[0]
            if where.setdefault(name, here) != here:
                return
        if re.search("cursor|select|focus|highlight", path):
            pointers.append(here)
    if len(where) != 9 or len(set(where.values())) != 9:
        return
    selected = set()
    for marker in pointers:
        distances = sorted((math.dist(marker, p), k) for k, p in where.items())
        if distances[0][0] < 0.4 * distances[1][0]:
            selected.add(distances[0][1])
    return next(iter(selected)) if len(selected) == 1 else None


class SwapProof:
    def __init__(self):
        self.pending = None

    def tick(self, t, old, new, mask):
        q = self.pending
        wire = new["held"] == mask and bool(new["pressed"] & mask)
        if q and (
            t - q["start"] > 180
            or old["items"] != q["items"]
            or mask == 8192
            or not (
                q["area"]
                == (old["chapter"], old["room"], old["map"])
                == (new["chapter"], new["room"], new["map"])
            )
        ):
            self.pending = None
        if mask == 2048 and wire:
            self.pending = None
            if len(old["items"]) == 9 and old["items"] == new["items"]:
                goods = [r[0] for r in shown(old) if r[1] == "gear" and r[2]]
                if len(goods) == 1 and goods[0] not in old["items"]:
                    self.pending = dict(
                        start=t,
                        offer=goods[0],
                        items=old["items"][:],
                        money=old["gold"],
                        area=(old["chapter"], old["room"], old["map"]),
                        submit=None,
                        selected=None,
                    )
        q = self.pending
        if not q:
            return
        # A free chest can keep delivering gold as its gear selector
        # opens. Keep that observed credit separate from the later receipt.
        # A debit, trade or unobserved change may never use this path.
        if t > q["start"] and new["gold"] != old["gold"]:
            enters = (
                t == q["start"] + 1
                and not old["blocked"]
                and new["blocked"]
                and not mask
                and not new["held"]
                and not new["pressed"]
                and not new["events"]
                and new["hp"] == old["hp"]
                and new["items"] == old["items"]
                and new["gold"] > old["gold"] == q["money"]
                and any(n.startswith("BossChest/") for n in old.get("objectNames", ()))
                and not any(
                    n.startswith(("CollectorReroll/", "AbilityBuffDisplay/"))
                    for n in old.get("objectNames", ())
                )
            )
            if enters:
                q["opening_credit"] = dict(
                    at=t, before=old["gold"], after=new["gold"], amount=new["gold"] - old["gold"]
                )
            elif (
                new["gold"] > old["gold"]
                or q.get("opening_credit")
                or (mask != 4096 and (not q["submit"] or t - q["submit"] > 4))
            ):
                self.pending = None
                return
        if old["essence"] != new["essence"] or old["playerId"] != new["playerId"]:
            self.pending = None
        elif mask == 4096 and wire and old["blocked"] and new["room"] == old["room"]:
            q.update(submit=t, selected=indicated(old))

    def confirm(self, t, old, new, added, removed, spent):
        q = self.pending
        self.pending = None
        if (
            not q
            or not q["submit"]
            or not q["selected"]
            or not q["start"] < q["submit"] <= t <= q["submit"] + 4
        ):
            return
        if not (len(new["items"]) == 9 and new["items"] != old["items"]):
            return
        if added != [q["offer"]] or removed != [q["selected"]]:
            return
        observed = q.get("opening_credit")
        if observed and spent:
            return
        balance = observed["after"] if observed else q["money"]
        if old["gold"] != balance or new["gold"] != balance - spent:
            return
        receipt = dict(
            popup=q["start"],
            confirmation=q["submit"],
            before=q["selected"],
            offered=q["offer"],
            change=t,
            cost=spent,
        )
        if observed:
            receipt["opening_credit"] = observed
        return receipt
