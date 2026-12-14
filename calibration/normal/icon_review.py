"""Check the first proposed navigation key on a real unresolved equipment dialog.
Synthetic focus changes are labelled; never report them as a purchase.
"""

from basech import *
from exchange import selected, next_move, PendingSwap
from swap_proof import indicated
from chapter import cmd
from copy import deepcopy
from loadout import Build


def check(n, i, tag):
    v = runs(n, False)[i]
    file = batch(n) / v["file"]
    assert sha(file) == v["sha256"] and v["status"] == "unresolved_inventory_menu"
    bids = []
    pre = None
    pages = []
    with gzip.open(file, "rb") as src:
        for l in src:
            if l.startswith(b'{"kind":"decision"') and b'"valuation":' in l:
                q = json.loads(l)
                if q.get("code") == 98 and q.get("valuation", {}).get("remove"):
                    bids.append(q)
                    pages = []
            if not l.startswith(b'{"kind":"frame"') or b"ItemSelectPopup/Navigation/Item" not in l:
                continue
            s = json.loads(l)["state"]
            if s.get("menuFocus") and s["blocked"] and bids:
                pages.append(s)
    decision = bids[-1]
    plan = decision["valuation"]
    assert pages
    s = pages[0]
    old, grid = selected(s)
    assert old == indicated(s) and old != plan["remove"]
    move, which = next_move(s, plan)
    assert move in (10001, 10002, 10004, 10008)
    reads = 0
    for real in pages:
        focus, points = selected(real)
        assert focus == indicated(real) and plan["remove"] in points and real["items"] == s["items"]
        reads += 1
    target = next(
        z.split("|")[0]
        for z in s["menuGraphics"]
        if z.split("|")[0].endswith("/Item" + str(plan["slot"] + 1))
        and "/ItemSelectPopup/Navigation/" in z
    )
    # Counterfactual UI only. Move the overlay and focus coherently.
    fake = deepcopy(s)
    fake["menuFocus"] = target
    for j, z in enumerate(fake["menuGraphics"]):
        if "ItemSelectPopup/Navigation/Focus|" in z:
            fake["menuPoints"][2 * j : 2 * j + 2] = list(grid[plan["remove"]])
    assert next_move(fake, plan)[0] == 14096
    assert indicated(fake) == plan["remove"]
    for mutation in (
        "BasicCaerleonArmor",
        "OtherSword",
        "",
        "CarleonSword",
        "BasicCaerleonSwordBonus",
    ):
        altered = deepcopy(fake)
        altered["menuGraphics"] = [
            target + "|" + mutation if k.startswith(target + "|") else k
            for k in fake["menuGraphics"]
        ]
        assert next_move(altered, plan)[0] is None and indicated(altered) is None
    unknown = deepcopy(s)
    unknown["menuGraphics"] = [
        target + "|Unknown" if k.startswith(target + "|") else k for k in unknown["menuGraphics"]
    ]
    agent = PendingSwap()
    agent.propose(s, 1, decision.copy(), Build(True, "goods02"))
    proof = dict(
        source=v["sha256"],
        signals=reads,
        opening=decision["t"],
        intent=plan,
        focus=old,
        observed=s["frame"],
        next_button=move,
        simulated_submit_test=14096,
        negative=5,
        expected_plan=(agent.active or {}).get("plan"),
        explanation="No input submitted. All focus changes and mutations are synthetic.",
    )
    dest = LOG / "regression" / tag
    dest.mkdir(parents=True, exist_ok=False)
    seal(
        dest / "proof.json",
        proof | dict(code=manifest([BASE / "exchange.py", BASE / "swap_proof.py", Path(__file__)])),
    )
    print(reads, old, move, plan["remove"], "PASS five rejection cases")


if __name__ == "__main__":
    check(sys.argv[1], int(sys.argv[2]), sys.argv[3])
