"""Reference selector for real deployment. No torch, client access or hidden state."""

import numpy as np
from common51 import OUT, read, verify_low
from signals import inference, rule, CODES, expand

WIDTH = 52
HYSTERESIS = 0.35


def alternate(x):
    y = x.copy()
    for k in (0, 36):
        y[..., k + 12 : k + 24] = x[..., k + 24 : k + 36]
        y[..., k + 24 : k + 36] = x[..., k + 12 : k + 24]
    y[..., 76] = y[..., 14] * y[..., 1] < 0
    y[..., 77] = y[..., 15] < 0.4
    y[..., 78:80] = x[..., 78:80][..., ::-1]
    return y


def pair_features(x, opening, age):
    """Two representations indexed by role. No ID, map, seed, tick or future."""
    both = []
    for i, (k, o) in enumerate(((12, 24), (24, 12))):
        a = x[k : k + 12]
        b = x[o : o + 12]
        v = x[k + 36 : k + 48]
        w = x[o + 36 : o + 48]
        both.append(
            np.concatenate(
                (
                    x[:12],
                    x[72:76],
                    a,
                    b,
                    np.asarray(
                        [
                            v[0],
                            (v[3] - a[3]) * 8 * v[0],
                            (w[3] - b[3]) * 8 * w[0],
                            a[2] * x[1] < 0,
                            a[1] <= 0.25,
                            b[1] <= 0.25,
                            a[2] * b[2] < 0,
                            a[11] * b[11],
                            a[6] * a[10],
                            b[6] * b[10],
                            float(not opening and i == 0),
                            min(4, age) / 4 if not opening else 0,
                        ],
                        np.float32,
                    ),
                )
            )
        )
    return np.asarray(both, np.float32)


def scores(net, features):
    y = features
    for i in range(3):
        y = y @ net["w" + str(i)].T + net["b" + str(i)]
        if i != 2:
            y = np.tanh(y)
    return y[..., 0]


def policies():
    nets = {"low": verify_low()}
    for name in ("opening", "active"):
        path = OUT / "model" / (name + ".npz")
        with np.load(path, allow_pickle=False) as z:
            nets[name] = dict(z)
    nets["margin"] = read(OUT / "model/contract.json")["margin"]
    return nets


def decision(x, name, nets, opening, age):
    available = bool(x[12] and x[24])
    urg = bool(x[11] or (x[20] and x[22]) or (x[32] and x[34]))
    threshold = 0.0
    if name == "idle":
        return dict(
            values=[0.0, 0.0],
            threshold=0.0,
            urgent=urg,
            swap=False,
            choices=[0, 0],
            code=0,
            category=0,
            changes_key=False,
            available=[bool(x[12]), bool(x[24])],
        )
    if name in ("near", "guard", "nearest_live"):
        z = -x[[15, 27]]
    elif name == "far":
        z = x[[15, 27]]
    elif name == "low_hp":
        z = -x[[13, 25]]
    elif name == "warning":
        z = x[[19, 31]] * x[[18, 30]] * x[[22, 34]]
    elif name in ("opening", "active"):
        z = scores(nets[name], pair_features(x, opening, age))
        if name == "active" and not opening and not urg:
            threshold = nets["margin"] * (2 if age < 2 else 1)
    else:
        raise KeyError(name)
    flexible = name in ("nearest_live", "low_hp", "warning", "active")
    # Opening presentation is canonical nearest first. Ties preserve incumbent.
    swap = bool(available and (opening or flexible) and z[1] > z[0] + threshold)
    if opening and available and name == "far":
        swap = True
    y = alternate(x)
    if name == "guard":
        choices = [rule(x), rule(y)]
    else:
        logits = inference(nets["low"], np.stack((x, y)))
        choices = [CODES[int(k)] for k in logits.argmax(1)]
    return dict(
        values=z.tolist(),
        threshold=float(threshold),
        urgent=urg,
        swap=swap,
        choices=choices,
        code=choices[int(swap)],
        category=CODES.index(choices[int(swap)]),
        changes_key=choices[0] != choices[1],
        available=[bool(x[12]), bool(x[24])],
    )
