"""Directed-edge memory and replanning. Keys refer to the caller's state abstraction."""

from __future__ import annotations
from dataclasses import dataclass
from itertools import count
import heapq
import math
from collections.abc import Hashable, Mapping, Iterable, Callable
from typing import TypeVar, Generic

N = TypeVar("N", bound=Hashable)


@dataclass(frozen=True)
class Route(Generic[N]):
    path: tuple[N, ...]
    cost: float
    expanded: int

    @property
    def next_node(self) -> N | None:
        return self.path[1] if len(self.path) > 1 else None


class FailureMemory(Generic[N]):
    """Store confirmed failed transitions inside ONE task and map version.

    fresh: remember none. last: keep only the last edge for one replan.
    permanent: exclude for this episode. leased: retry after ttl replans.
    Call success() on an externally observed recovery, reset() on graph changes.
    Time is supplied by the caller rather than by a hidden environment timer.
    """

    MODES = ("fresh", "last", "permanent", "leased")

    def __init__(self, mode: str, ttl: int = 10):
        if mode not in self.MODES or type(ttl) is not int or ttl < 1:
            raise ValueError("unknown mode or invalid ttl")
        self.mode = mode
        self.ttl = ttl
        self.until: dict[tuple[N, N], int | float] = {}
        self.clock = -1

    def _tick(self, tick: int) -> None:
        if type(tick) is not int or tick < 0 or tick < self.clock:
            raise ValueError("time reversed or negative; reset at task boundaries")
        self.clock = tick
        for edge, v in list(self.until.items()):
            if tick > v:
                self.until.pop(edge)

    def fail(self, src: N, dst: N, tick: int) -> None:
        self._tick(tick)
        if self.mode == "fresh":
            return
        if self.mode == "last":
            self.until.clear()
        self.until[src, dst] = (
            math.inf
            if self.mode == "permanent"
            else tick + (1 if self.mode == "last" else self.ttl)
        )

    def success(self, src: N, dst: N, tick: int) -> None:
        self._tick(tick)
        self.until.pop((src, dst), None)

    def blocked(self, tick: int) -> frozenset[tuple[N, N]]:
        self._tick(tick)
        return frozenset(self.until)

    def reset(self) -> None:
        self.until.clear()
        self.clock = -1


def shortest_path(
    graph: Mapping[N, Iterable[tuple[N, float]]],
    start: N,
    goal: N,
    blocked: frozenset[tuple[N, N]] = frozenset(),
    heuristic: Callable[[N], float] | None = None,
    limit: int | None = None,
) -> Route[N]:
    """Dijkstra (h=0) or A* (admissible h with h(goal)=0).

    All edge weights must be finite and non-negative. Pre-validate reusable
    adjacency lists when adapting untrusted graphs. Use stable ordering of
    equally priced neighbors. An empty path never authorizes a transition.
    """

    def h(v):
        x = 0.0 if heuristic is None else float(heuristic(v))
        if not math.isfinite(x) or x < 0:
            raise ValueError("invalid heuristic")
        return x

    if h(goal) != 0:
        raise ValueError("goal heuristic must be zero")
    serial = count()
    heap = [(h(start), next(serial), 0.0, start)]
    best = {start: 0.0}
    previous = {}
    expanded = 0
    while heap:
        _, _, cost, v = heapq.heappop(heap)
        if cost != best[v]:
            continue
        if v == goal:
            path = [v]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return Route(tuple(reversed(path)), cost, expanded)
        if limit is not None and expanded >= limit:
            raise RuntimeError("expansion limit")
        expanded += 1
        for u, weight in graph.get(v, ()):
            if (v, u) in blocked:
                continue
            if not math.isfinite(weight) or weight < 0:
                raise ValueError("invalid edge cost")
            score = cost + weight
            if not math.isfinite(score):
                raise OverflowError("path cost")
            if score < best.get(u, math.inf):
                best[u] = score
                previous[u] = v
                heapq.heappush(heap, (score + h(u), next(serial), score, u))
    return Route((), math.inf, expanded)
