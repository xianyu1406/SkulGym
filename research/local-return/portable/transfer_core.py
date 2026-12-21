"""Offline, game-independent reference functions. Python 3.11+, standard library.

No screen control, simulator, history file, model, seed or specific game is required.
The adapter owns the observation boundary, legal options and units. Feed estimates
made from the current observation, never the eventual contents of a hidden reward.
"""
from __future__ import annotations
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import inf, isfinite
from typing import Protocol


@dataclass(frozen=True)
class State:
    scope: str                         # changes when the save/world changes
    revision: int                      # strictly increasing within a scope
    resources: Mapping[str, int | None]
    goals: frozenset[str]
    completed: frozenset[str]
    legal: frozenset[str]

    def pending(self) -> frozenset[str]:
        return self.goals - self.completed


@dataclass(frozen=True)
class Action:
    key: str
    cost: Mapping[str, int | None]
    grant: Mapping[str, int]
    value: float
    seconds: float = 0.0
    expected_loss: float = 0.0
    requires: frozenset[str] = frozenset()
    completes: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Scenario:
    weight: float
    following: tuple[Action, ...]       # mutually exclusive next opportunities


@dataclass(frozen=True)
class Rated:
    key: str
    why: str
    score: float | None
    now: float | None
    future: float | None


class Adapter(Protocol):
    """Only an adapter may observe or act. None of the bundled files implements one."""
    def observe(self) -> State: ...
    def choices(self, state: State) -> Sequence[Action]: ...
    def send(self, action: str, scope: str, revision: int, request_id: str) -> None: ...
    def receipt(self, request_id: str) -> State | None: ...


def _natural(x: object) -> bool:
    return type(x) is int and x >= 0


def _move(state: State, option: Action, reserve: Mapping[str, int],
          require_legal: bool = True) -> tuple[str, State | None]:
    if require_legal and option.key not in state.legal:
        return 'unavailable', None
    if not option.requires <= state.completed:
        return 'prerequisite', None
    wallet = dict(state.resources)
    for currency, fee in option.cost.items():
        cash = wallet.get(currency)
        if fee is None or (fee != 0 and cash is None):
            return 'unknown', None
        if not _natural(fee):
            raise ValueError('invalid fee')
        if not fee:
            continue
        if cash < fee:
            return 'unaffordable', None
        if cash - fee < reserve.get(currency, 0):
            return 'reserve', None
        wallet[currency] = cash - fee
    for key, amount in option.grant.items():
        if not _natural(amount):
            raise ValueError('invalid resource credit')
        if wallet.get(key) is not None:
            wallet[key] += amount
    return 'legal', State(state.scope, state.revision, wallet, state.goals,
                          state.completed | option.completes, state.legal)


def rank(state: State, actions: Sequence[Action], scenarios: Sequence[Scenario], *,
         reserve: Mapping[str, int], per_second: float, per_loss: float,
         goal_bonus: Mapping[str, float], discount: float = 1) -> list[Rated]:
    """One current action plus one future choice under each weighted scenario.

    A pass is available in the future. To compare doing nothing now, the
    adapter MUST expose a legal current pass. No currency can finance its own
    purchase. Hold, refill and permanently expand the unlock pool are actions,
    each with its own observed effect and continuation model.
    """
    if not state.scope or not _natural(state.revision):
        raise ValueError('scope or revision')
    if any(v is not None and not _natural(v) for v in state.resources.values()):
        raise ValueError('invalid resource')
    if any(not _natural(v) for v in reserve.values()):
        raise ValueError('invalid reserve')
    if not 0 <= discount <= 1 or any(not isfinite(v) or v < 0
            for v in (per_second, per_loss, *goal_bonus.values())):
        raise ValueError('valuation scales')
    if len({o.key for o in actions}) != len(actions):
        raise ValueError('duplicate candidate')
    if any(not isfinite(q.weight) or q.weight < 0 for q in scenarios):
        raise ValueError('scenario weights')
    mass = sum(s.weight for s in scenarios)
    if scenarios and (mass <= 0 or not isfinite(mass)):
        raise ValueError('no probability mass')

    def worth(old: State, change: Action) -> float:
        if not all(isfinite(v) for v in (change.value, change.seconds, change.expected_loss)):
            raise ValueError('invalid values')
        if change.seconds < 0 or change.expected_loss < 0:
            raise ValueError('negative duration or loss')
        bonus = sum(goal_bonus.get(k, 0) for k in sorted(old.pending() & change.completes))
        return change.value + bonus - change.seconds * per_second - change.expected_loss * per_loss

    out = []
    for a in actions:
        reason, after = _move(state, a, reserve)
        if after is None:
            out.append(Rated(a.key, reason, None, None, None))
            continue
        present = worth(state, a)
        expected = 0.0
        for q in scenarios:
            best = 0.0
            for offer in q.following:
                if _move(after, offer, reserve, require_legal=False)[1] is not None:
                    best = max(best, worth(after, offer))
            expected += q.weight * best / mass
        expected *= discount
        out.append(Rated(a.key, reason, present + expected, present, expected))
    return sorted(out, key=lambda r: (r.score is None, -r.score if r.score is not None else 0, r.key))


def execute_checked(io: Adapter, selected: str, observed: State, request: str) -> tuple[str, State | None]:
    """Demonstrate stale-decision rejection. A receipt alone is not proof of a reward."""
    if not request or not selected:
        raise ValueError('request and selection')
    current = io.observe()
    if current != observed:
        return 'stale', current
    if selected not in current.legal:
        return 'unavailable', current
    io.send(selected, current.scope, current.revision, request)
    fresh = io.receipt(request)
    if fresh is None:
        return 'unconfirmed', None
    if fresh.scope != current.scope or fresh.revision <= current.revision:
        return 'unconfirmed', fresh
    return 'observed', fresh


@dataclass(frozen=True)
class Window:
    start: float
    stop: float
    loss: float


def moving_box(position: tuple[float, float], velocity: tuple[float, float],
               radii: tuple[float, float], horizon: float, loss: float) -> Window | None:
    """Relative motion with constant velocity. Both bodies contribute to radii.
    Units must be consistent. Contact at endpoints counts. No acceleration, rotation
    or occlusion model. Rebuild the window after a change of velocity or posture.
    """
    if len(position) != 2 or len(velocity) != 2 or len(radii) != 2:
        raise ValueError('two axes required')
    if not all(isfinite(x) for x in (*position, *velocity, *radii, horizon, loss)):
        raise ValueError('non-finite input')
    if min(*radii, horizon, loss) < 0:
        raise ValueError('negative geometry, time or loss')
    enter, leave = 0.0, horizon
    for pos, speed, extent in zip(position, velocity, radii, strict=True):
        if speed == 0:
            if abs(pos) > extent:
                return None
            continue
        x, y = (-extent - pos) / speed, (extent - pos) / speed
        enter, leave = max(enter, min(x, y)), min(leave, max(x, y))
        if enter > leave:
            return None
    return Window(enter, leave, loss)


def protect(threats: Sequence[Window], legal_starts: Sequence[int], *,
            span: float, startup: float, opportunity: float) -> tuple[int | None, float]:
    """Return best start and avoided loss minus opportunity cost for one defense.

    Conservatively credit a contact only if its entire uncertainty window is
    covered. The caller must change trajectories before comparing a moving dodge
    with a stationary shield. Never combine two observations of the same hit.
    """
    if any(not isfinite(x) or x < 0 for x in (span, startup, opportunity)):
        raise ValueError('defense parameters')
    if any(not all(isfinite(v) for v in (q.start, q.stop, q.loss))
           or q.start < 0 or q.start > q.stop or q.loss < 0 for q in threats):
        raise ValueError('invalid contact')
    best, gain = None, 0.0
    for t in sorted(legal_starts):
        if not _natural(t):
            raise ValueError('nonnegative integer start required')
        start = t + startup
        value = sum(q.loss for q in threats if start <= q.start and q.stop <= start + span) - opportunity
        if value > gain:
            best, gain = t, value
    return best, gain

