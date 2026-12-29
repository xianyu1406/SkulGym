"""Portable next-control activation feedback. No action, map or character identifiers are special."""
from __future__ import annotations
from dataclasses import dataclass

from actuation_fit import Rates


def load_rates(entries):
    """Load one hierarchical count table. Reject inconsistent or coerced counts."""
    bank=Rates()
    for key,hit,n in entries:
        if type(hit)is not int or type(n)is not int or not 0<=hit<=n or n==0:
            raise ValueError("invalid count")
        valid=(not key or (type(key[0])is int and (
            len(key)==2 and (key[0]==0 and type(key[1])is bool or key[0]==1 and isinstance(key[1],str))
            or len(key)==3 and key[0]==2 and type(key[1])is bool and isinstance(key[2],str))))
        if not valid or tuple(key)in bank.sums:
            raise ValueError("duplicate or malformed key")
        bank.sums[tuple(key)]=[hit,n]
    if not entries:return bank
    rebuilt={}
    for key,(hit,n) in bank.sums.items():
        if len(key)!=3:continue
        for prefix in ((),(0,key[1]),(1,key[2]),key):
            r=rebuilt.setdefault(prefix,[0,0])
            r[0]+=hit;r[1]+=n
    if rebuilt!=bank.sums:
        raise ValueError("inconsistent hierarchy")
    return bank


@dataclass(frozen=True)
class Context:
    blocked: bool
    state: str

    def __post_init__(self):
        if type(self.blocked)is not bool or not isinstance(self.state,str):
            raise ValueError("incorrect state type")

    def encode(self):
        return dict(blocked=self.blocked,state=self.state)


@dataclass(frozen=True)
class Offer:
    probability: float
    observations: int
    parents: int
    group_known: bool


class Receiver:
    """A single controlled actor and command family. No retries are inferred.

    First settle the previous frame, then ask for a score and mark only the
    applied command. If a boundary changes or a signal is missing, censor
    instead of counting a failure. A new run can start with an empty book.
    """
    def __init__(self,prior=()):
        self.bank=load_rates(prior)
        self.last=-1
        self.pending=None
        self.observed=self.excluded=0

    def estimate(self,context):
        x=context.encode()
        _,cluster,state,both=self.bank.keys(x)
        return Offer(self.bank.predict(x)["joint"],
              self.bank.sums.get(both,(0,0))[1],
              self.bank.sums.get(cluster,(0,0))[1],
              state in self.bank.sums)

    def issue(self,tick,body,token,context):
        if type(tick)is not int or tick<=self.last or self.pending is not None:
            raise ValueError("settle earlier observations first")
        if token is None or body is None:
            raise ValueError("missing action or body")
        offer=self.estimate(context)
        self.pending=(tick,body,token,context)
        self.last=tick
        return offer

    def receive(self,tick,body,readback,occurred):
        if self.pending is None:return "unsolicited"
        earlier,source,token,context=self.pending
        if type(tick)is not int or tick<=earlier:
            raise ValueError("out-of-order observation")
        if occurred is not None and type(occurred)is not bool:
            raise ValueError("activation must be true, false or unknown")
        self.pending=None
        if tick!=earlier+1 or readback!=token or source!=body or occurred is None:
            self.excluded+=1
            return "censored"
        self.bank.consume(context.encode(),occurred)
        self.observed+=1
        return "started" if occurred else "not_started"

    def interrupt(self):
        if self.pending is not None:
            self.excluded+=1
            self.pending=None
