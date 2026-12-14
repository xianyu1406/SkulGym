"""Strict secondary verification of a transaction, including a same-tick receipt.
Never grants a win or alters a stored trial. Checks occurrences of credits and
debits from the live frame stream without importing policy code.
"""

from pathlib import Path
from collections import Counter, deque
import sys, io, gzip, json, csv, argparse, math

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, button, objects, digest


def changes(before, after):
    plus = list((Counter(after["items"]) - Counter(before["items"])).elements())
    minus = list((Counter(before["items"]) - Counter(after["items"])).elements())
    essence = after.get("essence") if before.get("essence") != after.get("essence") else None
    if essence:
        plus.append(essence)
    return plus, minus, max(0, before["gold"] - after["gold"])


def shown(s):
    observed = []
    for i, name in enumerate(s["objectNames"]):
        dx, dy, active, allowed, prompt, gate = s["objects"][6 * i : 6 * i + 6]
        if not active or not allowed:
            continue
        parts = name.split("/")
        if parts[0] == "DroppedGear" and prompt and len(parts) > 2:
            observed.append((parts[1], "gear", True))
        elif parts[0] == "AbilityBuffDisplay" and (prompt or abs(dx) < 0.55 and abs(dy - 1) < 0.75):
            observed.append((parts[1], "meal", bool(prompt)))
        elif parts[0] in ("CollectorReroll", "PurchasablePotion", "NpcTalk") and prompt:
            observed.append((parts[-1], parts[0], True))
    return observed


def inspect(raw, id, root):
    assert digest(raw) == root["sha256"]
    receipts = deque()
    transferred = []
    tick = 0
    last = None
    for item in gzip.GzipFile(fileobj=io.BytesIO(raw)):
        x = json.loads(item)
        if x["kind"] == "spawn":
            last = x["state"]
            continue
        if x["kind"] != "frame":
            continue
        current = x["state"]
        tick += 1
        if last["room"] != current["room"] or last["chapter"] != current["chapter"]:
            receipts.clear()
        wire = button(x["key"])
        if wire == 2048 and wire == current["held"] and current["pressed"] & 2048:
            for title, kind, menu in shown(last):
                receipts.append((tick, title, kind, menu))
        while receipts and tick - receipts[0][0] > 4:
            receipts.popleft()
        if (
            current["gold"] < last["gold"]
            or last["items"] != current["items"]
            or last.get("essence") != current.get("essence")
        ):
            plus, minus, spent = changes(last, current)
            eligible = [
                q
                for q in receipts
                if (not plus and spent and q[2] != "gear") or (q[2] == "gear" and q[1] in plus)
            ]
            good = not minus and len(plus) <= 1 and bool(eligible)
            at, label, kind, prompt = eligible[-1] if eligible else (None, "", "", False)
            verified = (
                good and (not spent or at == tick) and last["playerId"] == current["playerId"]
            )
            if good:
                receipts.remove(eligible[-1])
            transferred.append(
                dict(
                    id=id,
                    t=tick,
                    room=last["room"],
                    name=last["map"],
                    change=" ".join(plus),
                    removal=" ".join(minus),
                    paid=spent,
                    prior=last["gold"],
                    next=current["gold"],
                    press=at,
                    prompt=prompt,
                    kind=kind,
                    offer=label,
                    hp_delta=current["hp"] - last["hp"],
                    matched=verified,
                )
            )
        last = current
    return transferred


def batch(arc, n):
    data = arc.read("reports-normal/runs/" + n + "/session.json")
    locked = arc.read("reports-normal/registration/" + n + ".json")
    rows = arc.read("reports-normal/results/" + n + "/steps.json")
    assert len(data["trials"]) == len(rows) == len(locked["plan"])
    assert all(
        data.get(k) for k in ("game_exited", "removed", "save_unchanged", "isolated", "matched")
    )
    res = []
    for i, trial in enumerate(data["trials"]):
        assert i == trial["id"] == rows[i]["id"]
        if trial["status"] != "second_control":
            continue
        out = inspect(arc.raw("reports-normal/runs/" + n + "/" + trial["file"]), i, trial)
        warnings = [z for z in out if not z["matched"]]
        print(
            n,
            i,
            "movements",
            len(out),
            "unresolved",
            len(warnings),
            "original full",
            rows[i]["full"],
            flush=True,
        )
        for v in warnings:
            print(v, flush=True)
        res.extend(out)
    return res


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--runs", nargs="+", required=True)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    archive = Archive(a.root)
    details = []
    for n in a.runs:
        for tx in batch(archive, n):
            details.append(dict(batch=n, **tx))
    if a.output:
        with a.output.open("x", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(details[0]))
            w.writeheader()
            w.writerows(details)
    if any(not row["matched"] for row in details):
        raise ValueError("review unresolved transfers")
