"""Causal association of current price graphics and displayed stock.
A cache belongs to exactly one visit. Positions only bind repeated sightings;
they do not carry targeting or pricing rules across maps.
"""

import math
from collections import Counter

from basech import obj


def signals(s):
    if not s.get("priceScan") or s.get("priceFault"):
        return []
    numbers = s.get("priceAmounts") or ()
    positions = s.get("pricePoints") or ()
    if len(positions) != 3 * len(numbers):
        return []
    result = []
    for j, n in enumerate(numbers):
        x, y, kind = positions[3 * j : 3 * j + 3]
        if kind not in (1, 2, 3) or not 10 <= n <= 99999 or not all(map(math.isfinite, (x, y))):
            continue
        result.append((x, y, n))
    return result


def shown_price(post, offers):
    x, y, _price = post
    possible = []
    for q in offers:
        dx = x - q["x"]
        dy = y - q["y"]
        if not q["active"] or not q["interactive"]:
            continue
        if q["category"] == "DroppedGear" and abs(dx) < 0.5 and -2.3 < dy < -0.6:
            possible.append(q)
        if q["category"] == "AbilityBuffDisplay" and abs(dx) < 1.36 and 0.85 < dy < 2.65:
            possible.append(q)
    if len(possible) == 1:
        return possible[0]


class ShelfPrices:
    def __init__(self):
        self.latest = {}
        self.reset_tick = -1
        self.nsamples = 0
        self.misses = 0

    def forget(self, t):
        self.latest.clear()
        self.reset_tick = t

    def update(self, s, t):
        if not s.get("priceScan"):
            return
        if s.get("priceFault"):
            self.misses += 1
            return
        self.nsamples += 1
        stock = [
            q
            for q in obj(s)
            if q["category"] in ("DroppedGear", "AbilityBuffDisplay")
            and q["active"]
            and q["interactive"]
        ]
        labels = Counter(q["name"] for q in stock)
        for name in list(self.latest):
            if labels[name] != 1:
                self.latest.pop(name)
        gathered = {}
        for post in signals(s):
            offer = shown_price(post, stock)
            if not offer or labels[offer["name"]] != 1:
                continue
            gathered.setdefault(offer["name"], []).append((offer, post[2]))
        for name, values in gathered.items():
            if len({v for _, v in values}) != 1:
                self.latest.pop(name, None)
                continue
            q, n = values[0]
            old = self.latest.get(name)
            if (
                not old
                or old["price"] != n
                or t - old["tick"] > 96
                or abs(old["x"] - q["x"]) > 0.25
            ):
                self.latest[name] = dict(price=n, tick=t, x=q["x"], samples=1)
            elif t > old["tick"]:
                old.update(tick=t, samples=old["samples"] + 1)

    def match(self, q, t):
        p = self.latest.get(q["name"])
        if (
            not p
            or p["tick"] <= self.reset_tick
            or not 0 <= t - p["tick"] <= 390
            or abs(q["x"] - p["x"]) > 0.31
            or p["samples"] < 2
        ):
            return
        return dict(price=p["price"], sightings=p["samples"], age=t - p["tick"])
