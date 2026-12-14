"""Track a receipt-backed, ratio-preserving capacity reduction after a
confirmed item replacement. Do not subtract arbitrary HP changes."""

from collections import Counter
from math import ceil


def applied(menu, b, s, t):
    r = menu.active
    if not r or r.get("ack") is None or not 1 <= t - r["ack"] <= 4:
        return False
    if len(s["items"]) != 9 or r["inventory"] != b["items"]:
        return False
    plan = r["plan"]
    return Counter(s["items"]) - Counter(b["items"]) == Counter([plan["item"]]) and Counter(
        b["items"]
    ) - Counter(s["items"]) == Counter([plan["remove"]])


def split(b, s, event, t, when):
    if when is None or t - when != 1:
        return 0.0
    q = event["ledger"]
    decrease = b["hp"] - s["hp"]
    if not (
        decrease > 0
        and b["maxHp"] > s["maxHp"] > 0
        and 0 < s["hp"] <= s["maxHp"]
        and b["hp"] <= b["maxHp"]
        and (
            b["hp"] == b["maxHp"]
            and s["hp"] == s["maxHp"]
            or (
                b["hp"] < b["maxHp"]
                and s["hp"] == ceil(b["hp"] * s["maxHp"] / b["maxHp"])
                and b["held"] == 4096
                and b["pressed"] & 4096
                and not s["held"]
                and not s["pressed"]
                and not b["events"]
                and not b["blocked"]
                and not s["blocked"]
                and s["essence"] == b["essence"]
                and len(s["items"]) == 9
                and q["taken"] == 0
                and q["shield"] == 0
            )
        )
        and s["taken"] == b["taken"]
        and b["playerId"] == s["playerId"]
        and b["room"] == s["room"]
        and s["items"] == b["items"]
        and s["gold"] == b["gold"]
        and not s["events"]
        and not q["contacts"]
        and not q["unmatched"]
        and not q["heal"]
        and q["damage"] == decrease
        and q["untied"] == decrease
        and q["residual"] == -decrease
    ):
        return 0.0
    event["capacity_change"] = dict(
        after_swap=when,
        loss=decrease,
        original_residual=q["residual"],
        original_untied=q["untied"],
        original_decrement=q["damage"],
    )
    q.update(untied=0.0, damage=0.0, residual=0.0, capacity_debit=decrease)
    event["loss"] = 0.0
    return decrease
