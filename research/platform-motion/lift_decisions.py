"""Bind one pre-impulse prediction to controls and actual physical contacts.

The data adapter treats acts following an interruption as unobserved.
We never assign outcomes to an unexecuted command or edited trajectory.
"""
from __future__ import annotations

import math
import struct
from statistics import median
from shadow_contacts import load,digest


def flag(r,k):
    if r[k] not in ("0","1"):
        raise ValueError("flag "+k)
    return r[k]=="1"


def num(r,k):
    v=float(r[k])
    if not math.isfinite(v):
        raise ValueError("finite "+k)
    return v


def verify_row(row,actual,enabled):
    for a,b in (("tick","tick"),("room","room"),("version","version"),("start","from"),
                ("goal","to"),("actor","head"),("effective","choice")):
        if row[a]!=actual[b]:
            raise ValueError("decision context "+a+" at "+row["tick"])
    if actual["requested"]!="1" or actual["ground"]!="1" or num(row,"goalX")!=num(actual,"goalX"):
        raise ValueError("intent")
    checked=flag(row,"inspected")
    exposed=flag(row,"exposed")
    selected=flag(row,"accepted")
    switched=flag(row,"changed")
    applied=flag(row,"applied")
    if not flag(row,"match") or applied!=(enabled and selected):
        raise ValueError("checked proposal")
    if not (0<=int(row["local"])<=int(row["samples"])<=9 and 0<=int(row["steps"])<=90000
            and int(row["shots"])>=0 and num(row,"micros")>=0):
        raise ValueError("bounds")
    if exposed and not checked or checked and int(row["samples"])==0:
        raise ValueError("unobserved model")
    if exposed and (num(row,"speed")<=0 or num(row,"shift")<=0 or min(int(row[k])for k in ("pad","target"))<0):
        raise ValueError("unbound launch")
    deltas=[num(row,k)for k in ("leftCost","centerCost","rightCost")]
    fee=num(row,"penalty")
    if min(deltas)<0 or fee!=median(deltas):
        raise ValueError("median")
    if fee>0 and not exposed or selected and (not exposed or fee<=0):
        raise ValueError("unexpected charge")
    if applied and int(row["proposal"])<0:
        raise ValueError("inaccessible proposal")
    if (row["base"]!=row["proposal"])!=switched or (switched and not selected):
        raise ValueError("changed proposal")
    if row["effective"]!=row["proposal" if applied else "base"]:
        raise ValueError("applied target")


def measure(rows,bid,window=240):
    if window<1:
        raise ValueError("follow-up length")
    t=int(bid["tick"])
    m=rows[t]
    src=int(bid["start"])
    dest={int(bid["goal"]),int(bid["proposal"])}
    if not flag(bid,"changed") or src in dest or min(dest)<0:
        raise ValueError("distinct options")
    st=int(bid["goal"])
    touch=None
    departure=arrival=returned=goal=None
    other=switched=interrupted=hits=0
    previous=m
    last=t
    stop="window"
    contacts=[]
    for i in range(t+1,t+window+1):
        now=rows.get(i)
        if now is None:
            stop="missing"
            break
        if any(now[k]!=m[k] for k in ("room","version","head")):
            stop="scene_or_actor"
            break
        if (not flag(now,"actorReady") or flag(now,"inputLock") or int(now["sampled"])!=262143
                or int(now["held"])!=int(previous["mask"])):
            stop="unavailable"
            break
        last=i
        other+=int(bool(int(previous["mask"])&~59))
        interrupted+=int(previous["requested"]!="1")
        switched+=int(previous["requested"]=="1" and int(previous["to"])!=st)
        hits+=int(flag(now,"ceiling"))
        grounded=flag(now,"ground")
        deck=int(now["from"]) if grounded else -1
        if grounded and deck<0:
            stop="unknown_ground"
            break
        if not grounded or deck!=src:
            if departure is None:
                departure=i-t
        if departure is not None and deck>=0 and (not flag(previous,"ground") or deck!=int(previous["from"])):
            if touch is None:
                touch=deck
            contacts.append([i-t,deck])
            if deck in dest and arrival is None:
                arrival=i-t
            if deck==src and arrival is None and returned is None:
                returned=i-t
            if deck==st and goal is None:
                goal=i-t
        previous=now
    # Existence of an observed target takes precedence over later censoring.
    return dict(tick=t,room=int(m["room"]),version=int(m["version"]),form=m["head"],source=src,
        goal=st,proposal=int(bid["proposal"]),baseline=int(bid["base"]),chosen=int(bid["effective"]),
        launch_count=int(bid["samples"]),own_count=int(bid["local"]),pad=int(bid["pad"]),
        suggested_action=int(m["proposedMask"]),issued=int(m["mask"]),demanded=int(m["to"]),
        depart=departure,first=touch,via=contacts,arrived=arrival,goal_at=goal,returned=returned,
        direct=arrival is not None and returned is None,through=last-t,why_stop=stop,
        later_goal_changes=switched,no_request=interrupted,non_move=other,roof=hits,
        damage_delta=float(previous["damageTaken"])-float(m["damageTaken"]),kills=int(previous["kills"])-int(m["kills"]))


def inspect(folder,mode):
    if mode not in ("observe","apply") or (folder/"lift-mode.txt").read_text("utf-8-sig").strip()!=mode:
        raise ValueError("expected treatment")
    raw=(folder/"actions.bin").read_bytes()
    if len(raw)%4:
        raise ValueError("tape")
    by={}
    for r in load(folder/"steering.tsv"):
        t=int(r["tick"])
        if t in by or not 0<=4*t<len(raw) or int(r["mask"])!=struct.unpack_from("<I",raw,4*t)[0]:
            raise ValueError("action")
        by[t]=r
    bids=list(load(folder/"lift-bids.tsv"))
    times=[int(row["tick"]) for row in bids]
    if times!=sorted(set(times)) or set(times)!={t for t,r in by.items()if r["planStage"]in ("1","2")}:
        raise ValueError("ground solve coverage")
    important=[];view=[]
    for row in bids:
        t=int(row["tick"])
        verify_row(row,by[t],mode=="apply")
        if flag(row,"exposed"):
            view.append(row)
        if flag(row,"changed"):
            important.append(measure(by,row))
    return dict(mode=mode,queries=len(times),inspected=sum(flag(r,"inspected")for r in bids),exposed=len(view),
        accepted=sum(flag(r,"accepted")for r in bids),changed=len(important),
        time_us=sum(num(r,"micros")for r in bids),work=sum(int(r["steps"])for r in bids),
        samples=view,decisions=important,first=important[0]if important else None,
        inputs={k:digest(folder/k)for k in ("actions.bin","steering.tsv","lift-bids.tsv","lift-mode.txt")},
        scope="Only factual motion was executed. Later switches and health are in the common observation window, not proof of causation.")
