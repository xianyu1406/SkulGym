"""Portable, forward-only interaction clocks. No inference or game dependency.

A proposal sees only the current context, caller clock and previous readback.
The output action and dispatch events are submitted separately after selection.
All thresholds and the clock unit belong to a supplied environment contract.
"""
from collections import Counter
from dataclasses import dataclass
import math
import struct


def check(condition, name):
    if not condition:
        raise ValueError(name)


def natural(v):
    return type(v) is int and v >= 0


@dataclass(frozen=True)
class Contract:
    unit: str
    precision: str
    minimum_steps: int
    issue_interval: float
    extra_interval: float
    initial_time: float
    response_window: int

    def quantize(self, value):
        check(type(value) in (float,int) and math.isfinite(value), "finite clock required")
        if self.precision == "single":
            return struct.unpack("<f", struct.pack("<f", value))[0]
        if self.precision == "integer":
            check(type(value) is int, "nonintegral clock")
            return value
        check(self.precision == "double", "unsupported precision")
        return float(value)

    def __post_init__(self):
        check(isinstance(self.unit,str) and bool(self.unit.strip()), "clock must be named")
        check(natural(self.minimum_steps) and natural(self.response_window)
              and self.response_window>0, "invalid step limits")
        check(self.quantize(self.issue_interval)>=self.quantize(self.extra_interval)>=0, "interval order")
        self.quantize(self.initial_time)


class Stream:
    """One in-order game session. Reset explicitly on game restart or clock reset."""
    def __init__(self, config, policy):
        check(policy in ("baseline","full","short"), "policy")
        self.c = config
        self.policy = policy
        self.last_request = None
        self.pending = self.ack = None
        self.in_step = False
        self.t = -1
        self.origin = config.quantize(config.initial_time)
        self.latest = self.origin
        self.context = None

    def enter(self, t, context, focus, previous, complete):
        check(not self.in_step and t==self.t+1 and natural(t), "sequence")
        check(natural(context) and natural(focus) and natural(previous) and type(complete) is bool, "state")
        self.in_step = True
        self.t, self.focus = t, focus
        if context != self.context:
            self.ack = None
        if self.pending is not None:
            last, room, action, target, sample = self.pending
            if last+1==t and room==context and complete and previous==action and sample is not None:
                self.ack = (last,target,sample)
        self.pending = None
        self.context = context
        self.issued = False

    def _time(self, value):
        now = self.c.quantize(value)
        check(now>=self.latest, "clock rollback")
        self.latest = now
        return now

    def request(self, now, last, continued):
        check(self.in_step and type(last) is int and last<=self.t and type(continued) is bool, "proposal")
        q = self.c.quantize
        now = self._time(now)
        origin = self.origin
        source, target, reference = -1,0,origin
        if self.ack is not None:
            stamp, obj, end = self.ack
            if stamp==last==self.last_request and stamp<self.t and origin<end<=now:
                source, target, reference = stamp,obj,end
        clean = self.t-last>=self.c.minimum_steps and not continued
        base = clean and q(now-origin)>=q(self.c.issue_interval)
        full = base and q(now-reference)>=q(self.c.issue_interval)
        short = base and q(now-reference)>=q(self.c.extra_interval)
        check(full<=short<=base,"baseline violation")
        selected = {"baseline":base,"full":full,"short":short}[self.policy]
        if selected:
            check(not self.issued, "more than one accepted request per step")
            self.issued = True
            self.last_request, self.origin = self.t,now
        return (self.t,base,full,short,selected,source,target,origin,reference)

    def leave(self, action, uses, events):
        check(self.in_step and natural(action) and type(uses) is bool, "action")
        self.in_step = False
        eligible = bool(self.issued and uses and self.focus)
        stack = []
        returned = False
        stamp = None
        calls = []
        for kind, obj, clock in events:
            check(natural(obj) and isinstance(kind,str), "event")
            if kind.startswith("time."):
                check(not obj and kind in ("time.start","time.accept","time.release","time.update",
                                           "time.interact","time.other"),"time source")
                now = self._time(clock)
                if eligible and returned and kind=="time.accept" and stamp is None:
                    stamp = now
            else:
                category, direction = kind.split(".")
                check(obj>0 and clock is None and category in ("down","up","contact","update"),"call")
                if direction=="in":
                    stack.append((category,obj))
                else:
                    check(direction=="out" and stack and stack.pop()==(category,obj),"call ordering")
                    calls.append((self.t,category,obj))
                    if eligible and category=="down" and obj==self.focus:
                        returned = True
        check(not stack,"incomplete call")
        if self.issued:
            self.ack = None
            if eligible:
                self.pending = (self.t,self.context,action,self.focus,stamp)
        return calls


def run(frames, config, mode):
    """Replay choices first. Only afterward compute retrospective reception labels."""
    stream = Stream(config,mode)
    requests, tape, calls = [], [], []
    prior = False
    rises = []
    key_use = {}
    for row in frames:
        t, context, focus, held, complete, proposals, key, use, events = row
        stream.enter(t,context,focus,held,complete)
        for values in proposals:
            requests.append(stream.request(*values))
        calls.extend(stream.leave(key,use,events))
        check(key_use.setdefault(key,use)==use, "renumbered action")
        if use and not prior:
            rises.append(t)
        prior = use
        tape.append((context,focus,held,complete,key,use))
    check(tape,"empty trace")
    by_t = {}
    for t,source,obj in calls:
        by_t.setdefault(t,[]).append((source,obj))
    edges = []
    selected = {v[0] for v in requests if v[4]}
    for pos,start in enumerate(rises):
        end = start+1
        while end<len(tape) and tape[end][5]:
            end+=1
        valid = end<len(tape) and all(tape[k+1][3] and tape[k+1][2]==tape[k][4] for k in range(start,end))
        context, focus = tape[start][:2]
        horizon = min(len(tape),start+config.response_window,
                      rises[pos+1] if pos+1<len(rises) else len(tape))
        seen = []
        for t in range(start,horizon):
            if tape[t][0]!=context:
                break
            seen.extend(by_t.get(t,()))
        targets = [source for source,obj in seen if obj==focus]
        status = ("unread" if not valid else "unfocused" if not focus else "received" if targets
                  else "other" if seen else "missing")
        edges.append((start,end-start,focus,start in selected,status,targets))
    return dict(frames=len(tape), requests=requests, edges=edges, calls=len(calls),
                unseen=sorted(selected-set(rises)),outside=sorted(set(rises)-selected),
                repeated=sum(1 for v in requests if v[1] and not v[4]),
                distinct=len({v[5] for v in requests if v[1] and not v[4]}),
                counts=dict(Counter(row[4] for row in edges)))
