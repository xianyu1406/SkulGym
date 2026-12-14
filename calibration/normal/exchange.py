"""A bounded, visible-selection-only equipment transaction. A displayed offer
is not counted as acquired until the native backpack actually changes."""

import math, re
from basech import obj
from valuation import tag
from progress55 import available


def normalized(s):
    return re.sub("[^0-9a-z]", "", s.lower())


def icons(s):
    graphics = s.get("menuGraphics") or []
    xy = s.get("menuPoints") or []
    if s.get("menuReadFailure") or len(xy) != len(graphics) * 2:
        return [], []
    gear = {normalized(q): q for q in s["items"]}
    marks = []
    items = []
    for j, slot in enumerate(graphics):
        path, _, value = slot.partition("|")
        low = path.lower()
        name = normalized(value)
        if any(k in low for k in ("hudcontainer", "leftbottom", "healthbar")):
            continue
        x, y = xy[2 * j : 2 * j + 2]
        if any(k in low for k in ("cursor", "select", "focus", "highlight")):
            marks.append((x, y, path))
        if not name:
            continue
        match = [
            q for k, q in gear.items() if k == name or name in ("icon" + k, k + "icon", "item" + k)
        ]
        if len(match) == 1:
            items.append((match[0], x, y, path))
    return items, marks


def inventory_menu(s):
    return "/ItemSelectPopup/" in (s.get("menuFocus") or "") or any(
        "/ItemSelectPopup/" in v for v in s.get("menuGraphics") or ()
    )


def visible_grid(s):
    # Bind a focused, currently drawn slot to the real backpack by both
    # displayed index and icon. Never turn a generic "Select" UI parent
    # into a cursor or assume a particular default slot.
    rows = s.get("menuGraphics") or []
    points = s.get("menuPoints") or []
    if s.get("menuReadFailure") or len(points) != len(rows) * 2 or len(s["items"]) != 9:
        return None, None
    focused = s.get("menuFocus") or ""
    where = {}
    current = None
    for j, line in enumerate(rows):
        path, _, value = line.partition("|")
        m = re.search(r"/ItemSelectPopup/Navigation/Item([1-9])$", path)
        if not m:
            continue
        i = int(m[1]) - 1
        icon = normalized(value)
        gear = s["items"][i]
        expected = normalized(gear)
        accepted = {expected, "icon" + expected, expected + "icon", "item" + expected}
        if gear == "DimLightDarkQuartz":
            accepted.add("dimlightdarkcite")
        # Two exact spellings occur for the same basic equipment family.
        # Never fuzzy-match unrelated icons or use their rarity.
        if expected.startswith("basiccarleon") and expected.count("carleon") == 1:
            accepted.add(expected.replace("carleon", "caerleon"))
        if not icon or icon not in accepted:
            continue
        v = tuple(points[2 * j : 2 * j + 2])
        if len(v) != 2 or not all(math.isfinite(x) for x in v):
            return None, None
        if gear in where and where[gear] != v:
            return None, None
        where[gear] = v
        if focused == path:
            current = gear
    if len(where) < 5 or len(set(where.values())) != len(where):
        return None, None
    return current, where


def selected(s):
    if inventory_menu(s):
        return visible_grid(s)
    glyphs, marks = icons(s)
    if len({q[0] for q in glyphs}) < 2:
        return None, None
    by = {}
    for q, x, y, path in glyphs:
        if q in by and by[q] != (x, y):
            return None, None
        by[q] = (x, y)
    chosen = set()
    for x, y, path in marks:
        pairs = sorted((math.hypot(x - a, y - b), q) for q, (a, b) in by.items())
        if len(pairs) > 1 and pairs[0][0] < pairs[1][0] * 0.40:
            chosen.add(pairs[0][1])
    if len(chosen) == 1:
        return next(iter(chosen)), by
    return None, by


def next_move(s, intent):
    if len(s["items"]) == 9 and not inventory_menu(s):
        return None, None
    current, points = selected(s)
    if not current or intent["remove"] not in points:
        return None, current
    if current == intent["remove"]:
        return 14096, current
    a, b = points[current]
    x, y = points[intent["remove"]]
    dx = x - a
    dy = y - b
    return 10000 + ((2 if dx > 0 else 1) if abs(dx) > abs(dy) else (4 if dy > 0 else 8)), current


class PendingSwap:
    def __init__(self):
        self.active = None
        self.history = []
        self.refused = set()
        self.last = -99
        self.abort = None
        self.stalled = False

    def propose(self, s, t, d, book):
        display = d.get("object") or {}
        if (
            self.active
            or d["code"] != 98
            or display.get("category") != "DroppedGear"
            or len(s["items"]) != 9
            or not display.get("popup")
            or d["task"] == "salvage"
            or not book.verified_item(tag(display))
        ):
            return
        options = book.alternatives(
            tag(display),
            s,
            price=(display.get("posted") or {}).get("price", book.quote(s))
            if d["task"] == "supply"
            else 0,
        )
        bid = max(options, key=lambda q: q["gain"])
        d["valuation"] = bid
        if bid["gain"] < 5 or bid["item"] in self.refused:
            return
        self.active = dict(
            start=t,
            plan=bid,
            inventory=list(s["items"]),
            gold=s["gold"],
            n=0,
            ack=None,
            no_signal=0,
            unresolved_reads=0,
            alternatives=sorted(
                [
                    p
                    for p in options
                    if p != bid
                    and p["gain"] >= max(8.0, 0.86 * bid["gain"])
                    and p["components"]["combination"] >= 0
                ],
                key=lambda p: -p["gain"],
            ),
        )
        self.last = t

    def finish(self, t, s, kind):
        record = self.active
        record.update(
            end=t, inventory_after=s["items"], cost=record["gold"] - s["gold"], result=kind
        )
        self.history.append(record)
        self.refused.add(record["plan"]["item"])
        self.active = None

    def control(self, s, t, cmd):
        r = self.active
        if self.abort is not None:
            if not s["blocked"] and not s["dialogue"]:
                self.abort = None
                return cmd(t, "swap_wait", 0, "exit_confirmed")
            if t - self.abort > 252:
                self.stalled = True
            if t - self.last >= 28:
                self.last = t
                return cmd(t, "swap_cancel", 18192, "retry_cancel")
            return cmd(t, "swap_wait", 0, "await_cancel_receipt")
        if not r:
            if inventory_menu(s) and (s["blocked"] or s["dialogue"]):
                self.abort = self.last = t
                return cmd(t, "swap_cancel", 18192, "unowned_gear_menu")
            return
        bid = r["plan"]
        if s["items"] != r["inventory"]:
            change = bid["remove"] not in s["items"] and bid["item"] in s["items"]
            self.finish(t, s, "verified_replacement" if change else "unexpected_change")
            return cmd(t, "swap_result", 0, "observe_equipment")
        if not s["blocked"] and not s["dialogue"]:
            if t - r["start"] > 15:
                self.finish(t, s, "not_opened")
            return cmd(t, "swap_wait", 0, "wait_for_menu")
        if t - self.last < 7:
            return cmd(t, "swap_wait", 0, "release_menu")
        if r["ack"] is not None:
            if t - r["ack"] > 64:
                self.finish(t, s, "unanswered_submit")
                self.abort = self.last = t
                return cmd(t, "swap_cancel", 18192, "no_inventory_receipt")
            return cmd(t, "swap_wait", 0, "await_inventory_receipt")
        action, now = next_move(s, bid)
        if (
            not action
            and now
            and inventory_menu(s)
            and r.get("alternatives")
            and not r.get("revised_from")
        ):
            confirmed, points = visible_grid(s)
            # A second rated option is allowed only when several scans
            # confirm the intended icon is unavailable. Do not convert a
            # missing/misplaced focus or an incomplete grid into a Submit.
            if (
                confirmed == now
                and points
                and len(points) >= 7
                and bid["remove"] not in points
                and s["items"] == r["inventory"]
                and s["gold"] >= r["gold"]
            ):
                r["unresolved_reads"] = r.get("unresolved_reads", 0) + 1
                other = next((p for p in r["alternatives"] if p["remove"] in points), None)
                if r["unresolved_reads"] >= 3 and other:
                    r["revised_from"] = bid
                    r["plan"] = bid = other
                    action, now = next_move(s, bid)
        if not action:
            r["no_signal"] += 1
        if t - r["start"] > 150 or r["n"] > 10 or r["no_signal"] > 20:
            self.finish(t, s, "cancel_requested")
            self.abort = self.last = t
            return cmd(t, "swap_cancel", 18192, "decline_unknown_selection")
        if not action:
            return cmd(t, "swap_wait", 0, "read_item_menu")
        self.last = t
        r["n"] += 1
        if action == 14096:
            r["ack"] = t
        return cmd(
            t,
            "equipment",
            action,
            "replace" if action == 14096 else "locate_selection",
            item=bid,
            selected=now,
            reranked_from=(r.get("revised_from") or {}).get("remove"),
        )
