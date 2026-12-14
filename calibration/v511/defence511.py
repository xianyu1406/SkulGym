"""A separately trained movement override. Neither of the original policies is changed."""

import numpy as np
from policy51 import alternate, CODES


def exposed(x):
    return bool(
        x[72] > 0
        and not x[2]
        and not x[4]
        and not x[5]
        and x[12]
        and x[24]
        and ((x[18] and x[15] < 0.62) or (x[30] and x[27] < 0.62))
    )


def override(x, item, nets, opening, age):
    y = alternate(x) if item["swap"] else x
    v = y
    for layer in range(3):
        v = v @ nets["defence"][f"w{layer}"].T + nets["defence"][f"b{layer}"]
        if layer < 2:
            v = np.tanh(v)
    label = int(v.argmax())
    eligible = exposed(y)
    key = label - 1 if eligible and label else item["code"]
    return item | dict(
        code=key,
        category=CODES.index(key),
        move_logits=v.tolist(),
        eligible=eligible,
        override=key != item["code"],
    )


def adapt(q, net):
    if q["arm"] == "target_ft":
        return net | dict(active=net["target_ft"])
    return net


def add_models(nets, folder):
    with np.load(folder / "target_ft.npz", allow_pickle=False) as z:
        nets["target_ft"] = dict(z)
    for v in nets["target_ft"].values():
        v.flags.writeable = False
    return nets
