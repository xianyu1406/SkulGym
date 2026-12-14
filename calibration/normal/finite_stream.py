"""Handle unavailable animation samples at the real sensor boundary.
A masked value is never a measurement of a new attack starting at age zero.
Unrecognized non-finite diagnostics are located and tagged in the frame log.
"""

import math
import json
from basech import typed


def observe_clocks(s):
    if "mechanismIds" in s:
        ids = s.pop("mechanismIds") or []
        labels = s.pop("mechanismLabels", []) or []
        roles = s.pop("mechanismRoles", []) or []
        coords = s.pop("mechanismBoxes", []) or []
        s["visibleMechanisms"] = []
        if len(ids) == len(labels) == len(roles) == len(coords) // 4 and not len(coords) % 4:
            s["visibleMechanisms"] = [
                dict(
                    id=k,
                    label=labels[j],
                    role=roles[j],
                    left=coords[4 * j],
                    right=coords[4 * j + 1],
                    bottom=coords[4 * j + 2],
                    top=coords[4 * j + 3],
                )
                for j, k in enumerate(ids)
            ]
        else:
            s["mechanismReadFailed"] = True
            s["unalignedMarks"] = [ids, labels, roles, coords]
    codes = s.get("enemyClockState")
    if codes is not None and len(codes) != len(s["enemyIds"]):
        raise ValueError("enemy clock alignment")
    for j, uid in enumerate(s.get("enemyIds", [])):
        slot = 13 * j + 10
        code = codes[j] if codes is not None else 0
        v = s["enemies"][slot]
        if code not in (0, 1, 2, 3, 4):
            raise ValueError("unrecognized clock code")
        if code >= 2 or v is None or not math.isfinite(v):
            if codes is None:
                s.setdefault("missing_phase", []).append({"actor": uid, "reason": reason(v)})
            s["enemies"][slot] = None
    v = s.get("motionTime")
    if s.get("motionClockState", 0) >= 2 or v is None or not math.isfinite(v):
        if v is not None and not math.isfinite(v):
            s.setdefault("missing_phase", []).append({"actor": s["playerId"], "reason": reason(v)})
        s["motionTime"] = None
    return s


def reason(v):
    return (
        "missing"
        if v is None
        else "NaN"
        if math.isnan(v)
        else "+Infinity"
        if v > 0
        else "-Infinity"
    )


def finite(v, path, issues):
    if isinstance(v, dict):
        return {k: finite(q, path + [k], issues) for k, q in v.items()}
    if isinstance(v, (list, tuple)):
        return [finite(q, path + [i], issues) for i, q in enumerate(v)]
    if hasattr(v, "tolist"):
        return finite(v.tolist(), path, issues)
    if isinstance(v, float) and not math.isfinite(v):
        issues.append([path, reason(v)])
        return None
    return v


def encode(row):
    try:
        return typed(row)
    except (ValueError, TypeError, OverflowError):
        issues = []
        cleaned = finite(row, [], issues)
        if issues:
            cleaned["nonfinite_fields"] = issues
        return typed(cleaned)
