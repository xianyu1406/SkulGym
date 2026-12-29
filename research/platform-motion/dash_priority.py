"""Same-event comparisons of initial movement directions, before and after restrictions."""
from collections import Counter, defaultdict

NAMES = ("pressed", "facing", "held_facing", "held_pressed")


def forecast(held, face, pressed):
    if any(d not in (-1, 0, 1) for d in (held, face, pressed)):
        raise ValueError("direction domain")
    return dict(zip(NAMES, (pressed, face, held or face, held or pressed), strict=True))


def compare(events):
    summary = {k: Counter(n=0, correct=0, absent=0, wrong=0) for k in NAMES}
    table = Counter(n=0, same_correct=0, fixed=0, lost=0, same_wrong=0, different=0)
    differences = []
    for r in events:
        choices = forecast(r["previous"], r["facing"], r["side"])
        true = r["move_direction"]
        if true not in (-1, 1):
            raise ValueError("missing direction label")
        for method, direction in choices.items():
            summary[method]["n"] += 1
            summary[method]["correct" if direction == true else "absent" if not direction else "wrong"] += 1
        old = choices["facing"]
        new = choices["held_facing"]
        key = ("same_correct" if old == true else "fixed") if new == true else ("lost" if old == true else "same_wrong")
        table[key] += 1
        table["n"] += 1
        table["different"] += int(new != old)
        if new != old:
            differences.append(dict(t=r["t"], tag=r["tag"], new=new, old=old, real=true, kind=key))
    table["net"] = table["fixed"] - table["lost"]
    return dict(scores={k: dict(v) for k, v in summary.items()}, pair=dict(table), changes=differences)


def report(rows):
    def section(usable):
        matched = compare(usable)
        slices = {}
        for key in ("tag", "form", "start", "ground"):
            groups = defaultdict(list)
            for sample in usable:
                groups[str(sample[key])].append(sample)
            slices[key] = {}
            for name, subset in groups.items():
                r = compare(subset)
                r.pop("changes")
                slices[key][name] = r
        switched = [r for r in usable if r["previous"] and r["previous"] == -r["side"]]
        opposed = [r for r in usable if r["side"] and r["side"] == -r["facing"]]
        matched.update(slices=slices, reverse=compare(switched), opposed=compare(opposed))
        return matched
    tight = [r for r in rows if r["consistent"]]
    broad = [r for r in rows if r["window"] and not r["protected_before"] and r["unit7"]]
    return dict(n=len(rows), strict=section(tight), broader=section(broad))
