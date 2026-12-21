"""Audit a single append-only resource stream. Integer units only, no external IO."""

from __future__ import annotations
from dataclasses import dataclass
from collections.abc import Iterable


@dataclass(frozen=True)
class Event:
    seq: int
    kind: str
    ref: str
    owner: str
    item: str
    amount: int
    balance: int


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    issues: tuple[str, ...]
    reconstructed: int
    posted: int
    read: int


def reconcile(opening: int, closing: int, events: Iterable[Event], mode: str = "linked") -> Verdict:
    """Audit request/post pairs. Request deltas are authorizations, not debits.
    The net baseline checks only final balance. sequence adds order and prefixes.
    linked also binds a unique id to owner, resource and amount in both events.
    A torn log is flagged, not healed. A self-consistent rewrite needs an
    independent trusted commitment or receipt outside this checker.
    """
    if mode not in ("net", "sequence", "linked"):
        raise ValueError("unknown criterion")
    if type(opening) is not int or type(closing) is not int:
        raise TypeError("integer balances required")
    pending = {}
    seen = set()
    current = opening
    issues = []
    posted = 0
    index = 0
    for index, e in enumerate(events, 1):
        if not isinstance(e, Event) or any(
            type(v) is not int for v in (e.seq, e.amount, e.balance)
        ):
            raise TypeError("invalid receipt schema")
        if any(type(v) is not str or not v.strip() for v in (e.kind, e.ref, e.owner, e.item)):
            raise ValueError("empty key")
        if e.kind not in ("request", "post"):
            raise ValueError("unknown event kind")
        if e.kind == "post":
            current += e.amount
            posted += 1
        if mode != "net":
            if e.seq != index:
                issues.append(f"{index}/sequence")
            if e.balance != current:
                issues.append(f"{index}/balance")
        if mode == "linked":
            binding = (e.owner, e.item, e.amount)
            if e.kind == "request":
                if e.ref in seen:
                    issues.append(f"{index}/duplicate")
                else:
                    seen.add(e.ref)
                    pending[e.ref] = binding
            elif pending.pop(e.ref, None) != binding:
                issues.append(f"{index}/unmatched")
    if mode == "linked" and pending:
        issues.append("open_requests")
    if current != closing:
        issues.append("closing_balance")
    return Verdict(not issues, tuple(issues), current, posted, index)
