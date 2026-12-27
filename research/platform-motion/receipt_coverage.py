"""Audit an isolated takeoff trace against the complete final command tape.

This reader is strict about event coverage. A legacy sparse trace can be
inventoried for omissions, but it cannot receive an execution certificate.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path

from actuation import Counts

JUMP = 16
ALLOWED = JUMP | 8 | 3
ALL = 262143
EXPECTED = ("tick room sampled held mask width height head action ground ceiling y inputLock "
            "actorReady shownHp transformed motorValid chance updateCount departureCount "
            "departed still unconfirmed").split()


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def buttons(raw):
    if len(raw)%4 or not raw:
        raise ValueError("invalid tape")
    data = [v for v, in struct.iter_unpack("<I",raw)]
    if any(v>ALL or v&3==3 or v&12==12 for v in data):
        raise ValueError("button domain")
    return data


def coverage(tape, visible):
    if not tape:
        raise ValueError("empty controls")
    if any(t<0 or t>=len(tape) for t in visible):
        raise ValueError("tick range")
    issued = {t for t,key in enumerate(tape) if key&JUMP}
    successor = {t+1 for t in issued if t+1<len(tape)}
    rising = {t for t in issued if not (t and tape[t-1]&JUMP)}
    plausible = {t for t in rising if tape[t]&~ALLOWED==0}
    pairable = {t for t in plausible if t+1<len(tape)}
    missing = sorted(t for t in pairable if t not in visible or t+1 not in visible)
    return dict(controls=len(tape),visible=len(visible),jump_controls=len(issued),rising=len(rising),
                plausible=len(plausible),pairs=len(pairable),unpaired=missing,
                missing_issued=sorted(issued-visible),missing_next=sorted(successor-visible),
                last_pending=int(len(tape)-1 in issued))


def as_flag(row, key):
    if row[key] not in ("0","1"):
        raise ValueError("invalid "+key)
    return row[key]=="1"


def number(row,key):
    x=float(row[key])
    if not math.isfinite(x):
        raise ValueError("nonfinite "+key)
    return x


def single(value):
    return struct.unpack("<f",struct.pack("<f",value))[0]


def valid(row):
    return (int(row["sampled"])==ALL and as_flag(row,"actorReady")
            and single(number(row,"width"))>single(.04) and single(number(row,"height"))>single(.2)
            and not as_flag(row,"inputLock") and not as_flag(row,"transformed") and number(row,"shownHp")>0)


def update(prior,now,issued):
    if not prior or int(prior["tick"])+1!=int(now["tick"]):
        return None
    if not (prior["room"]==now["room"] and prior["head"]==now["head"]
            and valid(now) and valid(prior) and issued&JUMP and not int(prior["held"])&JUMP
            and as_flag(prior,"ground") and not issued&~ALLOWED):
        return None
    if int(now["held"])!=issued or as_flag(prior,"ceiling") or as_flag(now,"ceiling") or not prior["head"]:
        return "unconfirmed"
    if not as_flag(now,"ground"):
        return "departed"
    delta=single(single(number(now,"y"))-single(number(prior,"y")))
    if abs(delta)<single(.06):
        return "still"
    return None


def verify(tape, reader, *, inventory=False):
    if not reader.fieldnames:
        raise ValueError("header")
    fields=reader.fieldnames
    required=("tick","mask") if inventory else EXPECTED
    if not all(fields.count(k)==1 for k in required) or (not inventory and len(set(fields))!=len(fields)):
        raise ValueError("ambiguous or absent field")
    seen=set()
    old=None
    last=-1
    actions={}
    detail={}
    events=Counter()
    maximum=0.
    first_unset=0
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("incomplete row")
        t=int(row["tick"])
        if not last<t<len(tape) or int(row["mask"])!=tape[t]:
            raise ValueError("sequence or command at "+str(t))
        seen.add(t)
        last=t
        if inventory:
            continue
        if not 0<=int(row["held"])<=ALL or not 0<=int(row["sampled"])<=ALL:
            raise ValueError("mask or sample at "+str(t))
        for key in ("y","width","height","shownHp"):
            number(row,key)
        for key in ("inputLock","ground","ceiling","actorReady","transformed"):
            as_flag(row,key)
        if valid(row)!=as_flag(row,"motorValid"):
            raise ValueError("physical validity at "+str(t))
        kind=update(old,row,tape[t-1] if t else 0)
        for key in ("departed","still","unconfirmed"):
            if as_flag(row,key)!=(kind==key):
                raise ValueError(key+" at "+str(t))
        if kind is not None:
            events[kind]+=1
        if kind in ("departed","still"):
            phase,head=old["action"],old["head"]
            actions.setdefault(phase,Counts()).observe(kind=="departed")
            detail.setdefault((phase,head),Counts()).observe(kind=="departed")
        if (int(row["updateCount"])!=events["departed"]+events["still"]
                or int(row["departureCount"])!=events["departed"]):
            raise ValueError("feedback count at "+str(t))
        phase,head=row["action"],row["head"]
        p=actions[phase].predict() if phase in actions else .70
        if (phase,head) in detail:
            p=detail[phase,head].predict(p)
        actual=number(row,"chance")
        # The private player can reset the navigator after observing tick
        # zero. Zero is an uninitialized value, never a valid probability.
        if t==0 and actual==0 and not tape[0]&JUMP:
            first_unset=1
        else:
            if not 0<=actual<=1 or abs(actual-p)>1e-5:
                raise ValueError("probability at "+str(t))
            maximum=max(maximum,abs(actual-p))
        old=row
    report=coverage(tape,seen)
    canonical=0 in seen and not report["missing_issued"] and not report["missing_next"]
    if not inventory and not canonical:
        raise ValueError("missing jump or response")
    if inventory:
        return dict(**report,certified=False,scope="presence only; no probability or control benefit certified")
    return dict(**report,certified=bool(events["departed"]+events["still"]>0),counts=dict(events),
                maximum_probability_error=maximum,uncalibrated_initial=first_unset,
                scope="observed control alignment only; no in-game improvement or equivalence inferred")


def audit(folder, inventory=False):
    source=folder/"steering.tsv"
    path=folder/"actions.bin"
    command=buttons(path.read_bytes())
    with source.open(encoding="utf-8-sig") as f:
        result=verify(command,csv.DictReader(f,delimiter="\t"),inventory=inventory)
    return dict(**result,files={source.name:sha(source),path.name:sha(path)})


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--inventory",action="store_true")
    flags=ap.parse_args()
    result=audit(flags.folder,flags.inventory)
    with flags.output.open("x",encoding="utf8") as f:
        json.dump(result,f,ensure_ascii=False,allow_nan=False,indent=1,sort_keys=True)
    print("verified",result["certified"],"pairs",result["pairs"],"unpaired",len(result["unpaired"]))
