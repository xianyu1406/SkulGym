"""Portable reference monitor. The adapter owns action semantics, not the monitor.

All identifiers are episode-local equivalence classes. A row contains only
what the controller knows immediately before handing off the current command.
"""
from dataclasses import dataclass
import gzip
from pathlib import Path
import struct
from typing import Iterator

HEADER = struct.Struct("<8sii")
ROW = struct.Struct("<17i")
ANSWER = struct.Struct("<3i")
SIGNALS = ("readable", "grounded", "requested", "guided", "changed_plan", "can_start",
           "quiet", "press", "prior_released", "was_submitted")
REASONS = ("waiting", "applied", "discontinuity", "readback", "left_origin", "owner_missing",
           "changed_goal", "other_command", "expired", "reconsider", "end_of_trace")


def require(ok, explanation):
    if not ok:
        raise ValueError(explanation)


@dataclass(frozen=True)
class Frame:
    tick: int
    room: int
    revision: int
    actor: int
    form: int
    generation: int
    floor: int
    goal: int
    source: int
    target: int
    operation: int
    focus: int
    executed: int
    held: int
    issued: int
    age: int
    signals: int

    @property
    def context(self):
        return self.room, self.revision, self.actor, self.form, self.generation

    @property
    def route(self):
        return self.source, self.target, self.operation, self.goal

    def flag(self, name):
        return bool(self.signals & 1 << SIGNALS.index(name))

    def owns(self):
        return (self.flag("requested") and self.flag("guided") and min(self.source,self.target,self.goal) >= 0
                and self.source != self.target)

    def begins(self):
        return self.owns() and self.age == 0 and self.floor == self.source and all(
            self.flag(k) for k in ("readable","grounded","press","prior_released","was_submitted"))


class ReceiptMonitor:
    """One outstanding request, no episode history, at most one release per request."""
    def __init__(self, lifetime=24):
        require(isinstance(lifetime,int) and lifetime >= 1, "positive time window required")
        self.lifetime = lifetime
        self.first = self.previous = None

    def _reason(self, row):
        origin = self.first
        if (row.context != origin.context or row.tick != self.previous.tick + 1
                or not row.flag("readable") or row.executed < origin.executed):
            return 2
        if row.held != self.previous.issued:
            return 3
        if row.executed > origin.executed:
            return 1
        if row.floor != origin.floor or not row.flag("grounded"):
            return 4
        if row.tick - origin.tick > self.lifetime:
            return 8
        if row.flag("press") or not row.flag("quiet"):
            return 7
        if not row.owns():
            return 5
        different_actor = row.focus and origin.focus and row.focus != origin.focus
        if (row.route != origin.route or row.flag("changed_plan") or row.age != row.tick - origin.tick
                or different_actor):
            return 6
        return 9 if row.flag("prior_released") and row.flag("can_start") else 0

    def observe(self, row):
        require(isinstance(row,Frame) and row.tick>=0 and 0<=row.signals<1<<len(SIGNALS), "invalid frame")
        result = None
        if self.first is not None:
            code = self._reason(row)
            if code:
                result = (self.first.tick,row.tick,code)
                self.first = None
        if self.first is None and row.begins():
            self.first = row
        self.previous = row
        return result

    def finish(self):
        result = (self.first.tick,self.previous.tick+1,10) if self.first is not None else None
        self.first = self.previous = None
        return result


def iter_frames(path) -> Iterator[Frame]:
    """Read one local stream in bounded chunks. Never execute code from a data file."""
    with gzip.open(Path(path),"rb") as f:
        header = f.read(HEADER.size)
        require(len(header)==HEADER.size, "missing header")
        tag,n,forms = HEADER.unpack(header)
        require(tag==b"SGOFFER1" and 1<=n<=1_000_000 and 1<=forms<=1000, "unknown input")
        done=0
        while done<n:
            size=min(n-done,1024)
            block=f.read(ROW.size * size)
            require(len(block)==ROW.size * size,"short observation")
            for x in ROW.iter_unpack(block):
                require(x[0]==done and 0<=x[4]<forms and 0<=x[-1]<1024, "order or range")
                done+=1
                yield Frame(*x)
        require(not f.read(1), "trailing data")


def run(rows, lifetime=24):
    monitor = ReceiptMonitor(lifetime)
    events=[]
    n=0
    for r in rows:
        require(r.tick==n,"not an ordered full trace")
        n+=1
        result = monitor.observe(r)
        if result is not None:
            events.append(result)
    last = monitor.finish()
    if last is not None:
        events.append(last)
    return n,events


def wire(events):
    output = bytearray(b"SGOFFER2")
    for start,end,code in events:
        require(0 <= start < end and 0 < code < len(REASONS), "bad decision")
        output.extend(ANSWER.pack(start,end,code))
    output.extend(ANSWER.pack(-1,len(events),sum(code==9 for _,_,code in events)))
    return bytes(output)
