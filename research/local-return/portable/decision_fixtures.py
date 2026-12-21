"""Two small numerical examples. No authentic game data or asset is needed."""

from fractions import Fraction as F
from dataclasses import dataclass
from itertools import product
from finite_control import exact, Outcome, Option


def chance(name, good, bad, success, loss):
    out = []
    if success:
        out.append(Outcome(good, success))
    if success < 1:
        out.append(Outcome(bad, 1 - success, loss))
    return Option(name, tuple(out))


@dataclass(frozen=True)
class Hazard:
    risk: tuple[F, F]
    attenuation: tuple[F, F]

    def terminal(self, s, goal):
        if goal != "survive":
            raise ValueError("goal")
        if s == "injured":
            return False
        if s[0] == 2:
            return True
        return None

    def choices(self, s, goal):
        step, unused = s
        p = self.risk[step]
        yield chance("continue", (step + 1, unused), "injured", 1 - p, 1)
        if unused:
            hit = p * (1 - self.attenuation[step])
            yield chance("protect", (step + 1, False), "injured", 1 - hit, 1)


def scheduled(index):
    def f(s, goal, horizon, actions):
        return "protect" if "protect" in actions and s[0] == index else "continue"

    return f


def risk_fixture(p, q, e, f, history, early_tie=True):
    model = Hazard((p, q), (e, f))
    origin = (0, True)
    goal = "survive"
    result = exact(model, origin, goal, 2)
    # Historical group sometimes protects at the first step and never at the second.
    # The score only observes the step, before the historical action is taken.
    seen = p * (1 - e * history)
    total = 1 + (1 - seen)
    label_brier = (seen * (1 - seen) + (1 - seen) * q * (1 - q)) / total
    raw_brier = label_brier + (p - seen) ** 2 / total

    def allocation(a, b):
        return 0 if a > b or a == b and early_tie else 1

    values = [exact(model, origin, goal, 2, choose=scheduled(i)).value.success for i in range(2)]
    check = [(1 - p * (1 - e)) * (1 - q), (1 - p) * (1 - q * (1 - f))]
    if values != check or result.value.success != max(check):
        raise ArithmeticError("forward/backward inconsistency")
    i = allocation(seen, q)
    j = allocation(p, q)
    return dict(
        stage1=p,
        stage2=q,
        eff1=e,
        eff2=f,
        historical_guard=history,
        expected_label_1=seen,
        label_brier=label_brier,
        untreated_brier=raw_brier,
        loss_gap=label_brier - raw_brier,
        forecast_schedule=i + 1,
        untreated_schedule=j + 1,
        early=values[0],
        late=values[1],
        forecast_success=values[i],
        untreated_success=values[j],
        optimal=result.value.success,
        gap=values[i] - values[j],
    )


def grid(early_tie=True):
    p = [F(i, 10) for i in (1, 3, 5, 7, 9)]
    e = [F(i, 4) for i in range(5)]
    for arm in product(p, p, e, e, [F(0), F(1, 2), F(1)]):
        yield risk_fixture(*arm, early_tie=early_tie)


@dataclass(frozen=True)
class Portfolio:
    credits: int
    owned: int
    supported: bool
    passed: bool

    def __post_init__(self):
        if (
            type(self.credits) is not int
            or self.credits not in range(4)
            or type(self.owned) is not int
            or self.owned not in range(4)
        ):
            raise ValueError("invalid resources")
        if type(self.supported) is not bool or type(self.passed) is not bool:
            raise ValueError("unknown completion flag")


class CollectionTask:
    """A tiny, known transition model rather than a reconstruction of any game."""

    def terminal(self, s, goal):
        if goal not in ("pass", "collect"):
            raise ValueError("goal")
        if s.passed and (goal == "pass" or s.owned == 3 and s.supported):
            return True
        return None

    def choices(self, s, goal):
        credits, owned, helped, done = s.credits, s.owned, s.supported, s.passed
        probabilities = [F(1, 4)]
        for bit, quality in [(1, F(9, 10)), (2, F(1, 20))]:
            if bit & owned:
                probabilities.append(quality)
            elif credits:
                target = Portfolio(credits - 1, owned | bit, helped, done)
                yield Option("unlock_" + str(bit), (Outcome(target, F(1)),))
        if not helped and credits >= 2:
            yield Option("support", (Outcome(Portfolio(credits - 2, owned, True, done), F(1)),))
        gain = min(3, credits + 1)
        p = sum(probabilities) / len(probabilities) + (F(1, 10) if helped else F(0))
        if done:
            if gain > credits:
                yield Option("try", (Outcome(Portfolio(gain, owned, helped, True), F(1)),))
        else:
            yield chance(
                "try",
                Portfolio(gain, owned, helped, True),
                Portfolio(gain, owned, helped, False),
                p,
                F(0),
            )


def estates():
    return [Portfolio(*q) for q in product(range(4), range(4), (False, True), (False, True))]


def independent_table(goal, horizon):
    """Iterate over the entire resource grid, with a direct probability formula."""
    if goal not in ("pass", "collect"):
        raise ValueError("goal")
    states = estates()
    base = {s: F(s.passed and (goal == "pass" or s.owned == 3 and s.supported)) for s in states}
    previous = base
    # Static independent check of the four pool averages.
    rates = [F(1, 4), F(23, 40), F(3, 20), F(2, 5)]
    for _ in range(horizon):
        current = {}
        for s in states:
            if base[s]:
                current[s] = F(1)
                continue
            c, m, t, z = s.credits, s.owned, s.supported, s.passed
            p = rates[m] + (F(1, 10) if t else 0)
            next_c = min(3, c + 1)
            good = previous[Portfolio(next_c, m, t, True)]
            bad = previous[Portfolio(next_c, m, t, z)]
            vals = [p * good + (1 - p) * bad]
            if c >= 2 and not t:
                vals.append(previous[Portfolio(c - 2, m, True, z)])
            if c:
                for key in (1, 2):
                    if not m & key:
                        vals.append(previous[Portfolio(c - 1, m | key, t, z)])
            current[s] = max(vals)
        previous = current
    return previous


def decisions():
    model = CollectionTask()
    for limit in range(1, 7):
        tab = {goal: independent_table(goal, limit) for goal in ("pass", "collect")}
        for state in estates():
            results = {}
            for goal, t in tab.items():
                x = exact(model, state, goal, limit)
                if x.value.success != t[state]:
                    raise AssertionError("reference mismatch")
                results[goal] = x
            yield limit, state, results
