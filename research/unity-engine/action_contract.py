"""Evidence boundaries for a single action-only counterfactual, with no engine dependency."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable

def count(z,minimum=0):
    if type(z)is not int or z<minimum:raise ValueError('invalid count')
    return z

def omit_one_hold(tape:Iterable[int],*,index:int,button:int,allowed:int):
    """Return a new tape and exclusive stop. Preserve every other bit and interval."""
    count(index,1);count(button,1);count(allowed,1)
    if button&(button-1)or not button&allowed:raise ValueError('one known bit required')
    out=list(tape)
    if any(count(z)&~allowed for z in out):raise ValueError('unknown command bits')
    if index>=len(out)or out[index-1]&button or not out[index]&button:raise ValueError('new press required')
    end=index
    while end<len(out)and out[end]&button:
        out[end]&=~button
        end+=1
    return tuple(out),end

@dataclass(frozen=True)
class Agreement:
    """Contiguous, verified equal lengths starting at zero. Zero means no proof."""
    before:int
    after:int
    def __post_init__(self):
        count(self.before);count(self.after)
    def at_action(self,position):
        p=count(position)
        return self.before>=p+1 and self.after>=p
    def through(self,stop):
        end=count(stop,1)
        return self.before>=end and self.after>=end

def evidence(*,position,horizon,originals,changed,repeat_changed,readback,safe):
    """Require independent repetitions against the same original reference.
    originals and changed contain one Agreement per replay; repeat_changed compares
    the two modified repetitions directly. All lengths are observed, never padded.
    """
    p=count(position);h=count(horizon,1)
    a=tuple(originals);b=tuple(changed)
    if len(a)!=2 or len(b)!=2 or not all(isinstance(q,Agreement)for q in (*a,*b,repeat_changed)):
        raise ValueError('two repetitions per arm required')
    if type(readback)is not bool or type(safe)is not bool:raise ValueError('explicit flags required')
    checks=dict(before=all(q.at_action(p)for q in (*a,*b)),control=all(q.through(p+h)for q in a),
        changed=repeat_changed.through(p+h),readback=readback,safe=safe)
    return dict(eligible=all(checks.values()),checks=checks)
