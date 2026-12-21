"""Pure offline, reproducible fixtures. Only the adapters can see hidden disturbances."""

from __future__ import annotations
from dataclasses import dataclass, replace
from random import Random
from fieldkit import Event


@dataclass(frozen=True)
class Network:
    visible: dict
    start: int
    goal: int
    # The planner receives only the visible adjacency list.
    release: dict

    def attempt(self, src, dst, tick):
        if dst not in {target for target, _ in self.visible.get(src, ())}:
            raise ValueError("unknown transition")
        return tick >= self.release.get((src, dst), 0)


def terrain(spec, kind, seed):
    rng = Random(seed)
    is_grid = kind.startswith("grid")
    rows, cols = spec["grid" if is_grid else "layered"]
    nodes = {r * cols + c: {} for r in range(rows) for c in range(cols)}
    for r in range(rows):
        for c in range(cols):
            a = r * cols + c
            if is_grid:
                for dr, dc in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                    if 0 <= r + dr < rows and 0 <= c + dc < cols:
                        nodes[a][a + dr * cols + dc] = 1
                if r + 1 < rows and c + 1 < cols and rng.random() < spec["directed_shortcuts"]:
                    nodes[a][a + cols + 1] = 1
            else:
                adjacent = (c + 1) % cols
                nodes[a][r * cols + adjacent] = 1
                if r + 1 < rows:
                    for target in rng.sample(range(cols), 2):
                        b = (r + 1) * cols + target
                        nodes[a][b] = 1
                        if rng.random() < 0.45:
                            nodes[b][a] = 1
                if r + 2 < rows and rng.random() < spec["directed_shortcuts"]:
                    nodes[a][(r + 2) * cols + rng.randrange(cols)] = 1
    # Fixed-size IDs are never an input feature. A random permutation also
    # prevents row-major IDs from becoming a persistent tie breaker.
    labels = list(nodes)
    rng.shuffle(labels)
    graph = {}
    release = {}
    for u, neighbors in nodes.items():
        adj = list(neighbors.items())
        rng.shuffle(adj)
        graph[labels[u]] = tuple((labels[v], w) for v, w in adj)
        for v, _ in adj:
            if kind == "grid_cut":
                fail = u % cols < cols // 2 <= v % cols
            elif kind == "grid_open":
                fail = False
            else:
                fail = rng.random() < spec["hidden_rate"]
            if fail:
                release[labels[u], labels[v]] = (
                    rng.randint(6, 22) if kind == "grid_expiring" else spec["action_limit"] + 1
                )
    return Network(graph, labels[0], labels[-1], release)


@dataclass(frozen=True)
class Task:
    lag: int
    missing: bool
    locked: bool


def workflow(spec, kind, seed):
    rng = Random(seed)
    jobs = []
    for i in range(spec["jobs"]):
        wait = (
            rng.randint(4, 9)
            if kind == "slow"
            else rng.randint(1, 5)
            if kind == "mixed"
            else rng.randint(1, 3)
        )
        hard = kind == "irreparable" and i == spec["jobs"] // 2
        need = hard or (kind == "mixed" and rng.random() < spec["missing_probability"])
        jobs.append(Task(wait, need, hard))
    return jobs


class SimQueue:
    """Independent simulated work queue. One call per tick. Slow jobs need repeated polling."""

    def __init__(self, jobs):
        self.jobs = jobs
        self.pending = [x.missing for x in jobs]
        self.done = 0
        self.polls = 0
        self.permission = None

    def call(self, action):
        task = self.jobs[self.done]
        answer = "ack"
        if action == "inspect":
            answer = (
                "irreparable"
                if task.locked
                else "missing"
                if self.pending[self.done]
                else "pending"
            )
            self.permission = self.done if answer == "missing" else None
        elif action == "repair":
            if self.permission != self.done or not self.pending[self.done] or task.locked:
                raise PermissionError("unconfirmed repair")
            self.pending[self.done] = False
            self.permission = None
        elif action == "advance":
            self.permission = None
            if not self.pending[self.done]:
                self.polls += 1
                if self.polls >= task.lag:
                    self.done += 1
                    self.polls = 0
        else:
            raise ValueError(action)
        # An acknowledgement conveys no information about the missing step.
        return self.done, answer


def ledger(spec, kind, seed):
    rng = Random(seed)
    opening = rng.randint(1500, 4500)
    balance = opening
    rows = []
    units = [rng.choice((-1, 1)) * rng.randint(1, 70) for _ in range(spec["transfers"])]
    for j, amount in enumerate(units):
        owner = f"agent-{rng.randint(1, 4)}"
        item = f"part-{rng.randint(1, 6)}"
        ref = f"op-{rng.randrange(1 << 54):014x}-{j}"
        rows.append(Event(len(rows) + 1, "request", ref, owner, item, amount, balance))
        balance += amount
        rows.append(Event(len(rows) + 1, "post", ref, owner, item, amount, balance))
    i = 2 * rng.randrange(1, len(units))
    if kind == "balanced_duplicate":
        # Reuse an earlier transaction key without changing any posted amount.
        for k in (i, i + 1):
            rows[k] = replace(rows[k], ref=rows[i - 2].ref)
    elif kind == "wrong_owner":
        rows[i + 1] = replace(rows[i + 1], owner="another-agent")
    elif kind == "gap":
        for k in range(i, len(rows)):
            rows[k] = replace(rows[k], seq=rows[k].seq + 1)
    elif kind == "orphan":
        rows[i + 1] = replace(rows[i + 1], ref="not-issued")
    elif kind == "bad_amount":
        rows[i + 1] = replace(rows[i + 1], amount=rows[i + 1].amount + 1)
    elif kind == "stale_after":
        rows[i + 1] = replace(rows[i + 1], balance=rows[i].balance)
    elif kind == "consistent_rewrite":
        for k in (i, i + 1):
            rows[k] = replace(rows[k], owner="another-agent")
    elif kind != "clean":
        raise ValueError(kind)
    return opening, balance, tuple(rows)
