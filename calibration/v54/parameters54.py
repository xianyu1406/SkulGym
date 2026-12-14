"""An exact warm-start transform for future trials; old searches used a bounded seed."""

import numpy as np


def exact_start(w):
    x = np.asarray(w, float)
    if len(x) != 15 or np.any(x[:9] <= 0) or not np.isclose(x[:9].sum(), 1.0):
        raise ValueError("normalized positive weights")
    z = np.r_[(x[9] - 24) / 96, x[10] / 0.19, x[11] / 4, (x[12:] - 0.1) / 0.9]
    if np.any(z <= 0) or np.any(z >= 1):
        raise ValueError("boundary requires the archived bounded transform")
    return np.r_[np.log(x[:9]), np.log(z / (1 - z))]
