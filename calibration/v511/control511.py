"""The gate acts only on voluntary changes. No future information or case metadata."""

import numpy as np
from common511 import OUT, V51, LOW, read, sha
from policy51 import policies as fixed, decision as vote, alternate, expand, CODES


def models(phase):
    d = fixed()
    if phase == "exam" and (OUT / "model/defence.npz").exists():
        with np.load(OUT / "model/defence.npz", allow_pickle=False) as z:
            d["defence"] = dict(z)
    for k, v in d.items():
        if isinstance(v, dict):
            for w in v.values():
                w.flags.writeable = False
    return d


def selection(x, arm, nets, opening, age):
    name = "active" if arm in ("key_gate", "category_gate", "hold_active", "defence") else arm
    item = vote(x, name, nets, opening, age)
    a, b = item["choices"]
    proposed = item["swap"]
    if not opening and proposed:
        if (
            arm == "hold_active"
            or (arm == "key_gate" and a == b)
            or (arm == "category_gate" and a // 3 == b // 3)
        ):
            item.update(swap=False, code=a, category=CODES.index(a))
    item.update(proposed=proposed, veto=bool(proposed and not item["swap"]), base_code=item["code"])
    if arm == "defence":
        from defence511 import override

        item = override(x, item, nets, opening, age)
    return item
