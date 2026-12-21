"""Small exact reference for a known, fully observed finite-horizon process.

Use only with a documented transition model. The caller owns state sufficiency,
the legal choice set and its probabilities. There is no game or file access.
A call always starts a fresh search, independent of any planner history.
"""

from dataclasses import dataclass
from collections.abc import Hashable, Callable, Iterable
from fractions import Fraction as F
from typing import Protocol
from functools import lru_cache


@dataclass(frozen=True)
class Outcome:
    next: Hashable
    probability: F
    harm: F = F(0)
    duration: int = 1


@dataclass(frozen=True)
class Option:
    name: str
    outcomes: tuple[Outcome, ...]


class Model(Protocol):
    def terminal(self, state: Hashable, goal: Hashable) -> bool | None: ...
    def choices(self, state: Hashable, goal: Hashable) -> Iterable[Option]: ...


@dataclass(frozen=True)
class Value:
    success: F
    harm: F
    duration: F


@dataclass(frozen=True)
class Plan:
    status: str
    action: str | None
    value: Value
    options: tuple[tuple[str, Value], ...]
    states: int


class SearchBudgetExceeded(RuntimeError):
    pass


class UnknownModel(ValueError):
    pass


def rational(x):
    return type(x) in (int, F)


def legal(options):
    if options is None:
        raise UnknownModel("Missing legal set. Supply [] only when no move is legal.")
    choices = list(options)
    used = set()
    for action in choices:
        if (
            type(action) is not Option
            or type(action.name) is not str
            or not action.name.strip()
            or action.name in used
        ):
            raise ValueError("Missing or duplicate legal action")
        used.add(action.name)
        if type(action.outcomes) is not tuple or not action.outcomes:
            raise UnknownModel("Missing transition kernel")
        mass = F(0)
        for edge in action.outcomes:
            if type(edge) is not Outcome:
                raise TypeError("Expected Outcome")
            if not rational(edge.probability) or not 0 < edge.probability <= 1:
                raise ValueError("Use positive rational probabilities")
            if not rational(edge.harm) or edge.harm < 0:
                raise ValueError("Use nonnegative rational harm")
            if type(edge.duration) is not int or edge.duration < 1:
                raise ValueError("Positive integer step count required")
            hash(edge.next)
            mass += edge.probability
        if mass != 1:
            raise UnknownModel("Probability mass does not equal one")
    return sorted(choices, key=lambda a: a.name)


def exact(
    model: Model,
    state: Hashable,
    goal: Hashable,
    remaining: int,
    *,
    choose: Callable[[Hashable, Hashable, int, tuple[str, ...]], str] | None = None,
    max_states: int = 20000,
) -> Plan:
    """Bellman recursion with exact probabilities. Success, harm, duration, name.

    If choose is supplied evaluate that fixed policy. Only the selected action
    is expanded by the policy evaluator. Remaining time is a hard limit. An
    option with any outcome outside the budget is excluded; split such an
    action into shorter timed phases when interrupted outcomes are meaningful.
    """
    hash(goal)
    hash(state)
    if type(remaining) is not int or not 0 <= remaining <= 160:
        raise ValueError("reference horizon 0..160")
    if type(max_states) is not int or max_states < 1:
        raise ValueError("invalid search cap")
    count = 0

    @lru_cache(None)
    def visit(s, n):
        nonlocal count
        count += 1
        if count > max_states:
            raise SearchBudgetExceeded("No partial plan returned")
        outcome = model.terminal(s, goal)
        if outcome is not None:
            if type(outcome) is not bool:
                raise UnknownModel("Expected True, False or None")
            return (
                "satisfied" if outcome else "failed",
                None,
                Value(F(int(outcome)), F(0), F(0)),
                (),
            )
        if not n:
            return "expired", None, Value(F(0), F(0), F(0)), ()
        actions = [
            a for a in legal(model.choices(s, goal)) if max(x.duration for x in a.outcomes) <= n
        ]
        if not actions:
            return "no_feasible_move", None, Value(F(0), F(0), F(0)), ()
        if choose is not None:
            name = choose(s, goal, n, tuple(q.name for q in actions))
            actions = [a for a in actions if a.name == name]
            if not actions:
                raise ValueError("Policy returned an unavailable action")
        values = []
        for action in actions:
            p = h = t = F(0)
            for e in action.outcomes:
                continuation = visit(e.next, n - e.duration)[2]
                p += e.probability * continuation.success
                h += e.probability * (continuation.harm + e.harm)
                t += e.probability * (continuation.duration + e.duration)
            values.append((action.name, Value(p, h, t)))
        name, best = min(values, key=lambda x: (-x[1].success, x[1].harm, x[1].duration, x[0]))
        return "planned", name, best, tuple(values)

    try:
        answer = visit(state, remaining)
    finally:
        visit.cache_clear()
    return Plan(*answer, count)
