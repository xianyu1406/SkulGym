"""Measure evidence strength using the recorded past. Neither replay labels nor map identities enter the deployed agent."""

from common56 import *
from statistics import median


def number(r, k):
    return float(r[k] or 0)


def summarize(out):
    source = csvread(out / "unbound.csv")
    alerts = csvread(out / "warnings.csv")
    leads = csvread(out / "leads.csv")
    event_rows = []
    timing = []
    summaries = []
    for key, items in group(source, "phase", "id", "level", "uid"):
        points = []
        past = []
        for v in items:
            loc = (number(v, "event_x"), number(v, "event_y"))
            y = number(v, "y")
            first = not v["previous"]
            moving = any(math.dist(loc, q) > 0.55 for q in points)
            stable = any(abs(y - q) < 0.65 for q in past)
            cat = (
                "first_unknown"
                if first
                else "moving_evidence"
                if moving
                else "height_supported"
                if v["fall"] == "1" and stable and v["grounded_between"] == "True"
                else "continuous_possible"
                if v["grounded_between"] == "False" and number(v, "travel") < 1.5
                else "unknown"
            )
            event_rows.append(
                v
                | dict(
                    evidence=cat,
                    first=int(first),
                    left_and_returned=int(
                        bool(
                            not first
                            and number(v, "travel") > 1.5
                            and v["grounded_between"] == "True"
                        )
                    ),
                )
            )
            points.append(loc)
            past.append(y)
    csvout(out / "types.csv", event_rows)
    for label, part in group(source, "phase", "room", "event_x", "event_y"):
        rows = [r for r in part if r["previous"]]
        if not rows:
            continue
        summaries.append(
            label
            | dict(
                n=len(part),
                repeat=len(rows),
                total=sum(number(r, "damage") for r in part),
                repeated_hp=sum(number(r, "damage") for r in rows),
                descending=sum(r["fall"] == "1" for r in rows),
                between=sum(r["grounded_between"] == "True" for r in rows),
                at_decision=sum(v["decision_ready"] == "True" for v in rows),
                pre_ready=sum(v["ready"] == "True" for v in rows),
                cd_zero=sum(number(v, "cd") == 0 for v in rows),
                no_defence=sum(v["defense"] == "none" for v in rows),
                far=sum(number(v, "return_distance") > 1.2 for v in rows),
                min_x=min(number(r, "x") for r in rows),
                max_x=max(number(r, "x") for r in rows),
            )
        )
    csvout(out / "patterns.csv", summaries)
    for label, part in group(alerts, "method"):
        totals = {
            k: sum(number(q, k) for q in part)
            for k in "decisions targets target_hp warned_hits warned_hp alerts correct late unknown no_hit_in_20 repeated_alerts first_missed".split()
        }
        vals = [number(r, "lead") for r in leads if r["method"] == label["method"] and r["lead"]]
        timing.append(
            label
            | totals
            | dict(
                lead_p50=median(vals),
                recall=totals["warned_hits"] / totals["targets"],
                per1000=1000 * totals["no_hit_in_20"] / totals["decisions"],
            )
        )
    csvout(out / "forecast.csv", timing)
    runs = csvread(out / "runs.csv")
    csvout(
        out / "groups.csv",
        [
            k
            | dict(
                n=len(part),
                **{
                    z: sum(number(q, z) for q in part)
                    for z in "frames logged_loss logged_heal damage heal shield overflow abs_residual unmatched linked revisits dash_requests confirmed".split()
                },
            )
            for k, part in group(runs, "phase")
        ],
    )
    print("historical forecasts", len(timing), "unbound events", len(event_rows))


if __name__ == "__main__":
    summarize(OUT / "history")
