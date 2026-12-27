"""Compare an intended destination and a revised destination on the same physical event.

Game-independent, no duration or identity conventions. A token is a
nonempty string local to one decision context; None denotes missing data.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import dataclass,asdict
from itertools import product
from pathlib import Path
import argparse,json,math

@dataclass(frozen=True)
class Switch:
    episode:str
    index:int
    original:str|None
    revised:str|None
    result:str|None
    context:str
    intervention:bool
    def validate(self):
        if (type(self.episode)is not str or not self.episode or type(self.index)is not int or
            self.index<0 or type(self.context)is not str or not self.context or type(self.intervention)is not bool):
            raise ValueError("event key or condition")
        for x in (self.original,self.revised,self.result):
            if x is not None and (type(x)is not str or not x):raise ValueError("invalid token")
    def label(self):
        self.validate()
        if None in (self.original,self.revised,self.result):return 'unknown'
        if self.original==self.revised:return 'both' if self.result==self.original else 'neither_same'
        if self.original==self.result:return 'original_only'
        if self.revised==self.result:return 'revised_only'
        return 'neither_changed'
    def bounds(self):
        self.validate()
        # Unknown identities can coincide with any known one, or with
        # distinct previously unobserved identities. Three extra atoms
        # are sufficient to enumerate every equality pattern.
        row=(self.original,self.revised,self.result)
        choices=list(dict.fromkeys(t for t in row if t is not None))+[0,1,2]
        values=[]
        for old,new,out in product(*(choices if t is None else (t,) for t in row)):
            values.append(int(out==new)-int(out==old))
        return min(values),max(values)

def report(events):
    rows=list(events)
    slots=set();parts=Counter();lo=hi=0
    for row in rows:
        row.validate();slot=row.episode,row.index
        if slot in slots:raise ValueError('duplicate physical event')
        slots.add(slot);parts[row.label()]+=1
        low,high=row.bounds();lo+=low;hi+=high
    total=len(rows);joint=total-parts['unknown']
    a=parts['both']+parts['original_only'];b=parts['both']+parts['revised_only']
    assert b-a==parts["revised_only"]-parts["original_only"]
    return dict(episodes=len({r.episode for r in rows}),observed=total,complete=joint,
                missing=parts["unknown"],old_hits=a,new_hits=b,classes=dict(parts),
                gap=(b-a)/joint if joint else None,
                conditional_bounds=[lo/total,hi/total]if total else None)

def evaluate(rows):
    rows=list(rows)
    per_case=defaultdict(list);conditions=defaultdict(list)
    for row in rows:
        row.validate();per_case[row.episode].append(row)
        conditions[row.context].append(row)
    return dict(all_events=report(rows),without_other_intervention=report(x for x in rows if not x.intervention),
        by_episode={k:report(v)for k,v in per_case.items()},
        by_context={k:dict(all=report(v),uninterrupted=report(x for x in v if not x.intervention)) for k,v in conditions.items()},
        scope="Descriptive difference on one observation set. Neither candidate hit rate measures whole-task value. Missing-event bounds are not confidence intervals.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("events",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    data=json.loads(a.events.read_bytes())
    if data.get("schema")!="motion-goal-observation/1":raise ValueError("version")
    result=evaluate(Switch(**x)for x in data["events"])
    with a.output.open("x",encoding="utf8")as f:json.dump(result,f,ensure_ascii=False,indent=1,sort_keys=True,allow_nan=False)
    for label,v in result["by_episode"].items():
        print(label,v["complete"],v["missing"],v["old_hits"],v["new_hits"],v["conditional_bounds"])
if __name__=="__main__":main()
