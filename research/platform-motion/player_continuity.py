"""Follow a player's body beyond a form switch only with consecutive physical evidence."""
from __future__ import annotations
from shadow_contacts import load
from lift_decisions import flag
from first_exposure import interval


def follow(states, trigger, *, same_form, horizon=240):
    t=trigger["tick"]
    root=states[t]
    src,goal=trigger["source"],trigger["goal"]
    if src<0 or goal<0 or src==goal or int(root["from"])!=src or int(root["to"])!=goal or not flag(root,"ground"):
        raise ValueError("start")
    switched=[]
    previous=root
    departure=arrival=None
    contacts=[]
    valid=0
    masked=off_goal=off_move=0
    end="window"
    first_goal_shift=None
    for j in range(1,horizon+1):
        r=states.get(t+j)
        if r is None:
            end="missing"
            break
        if r["version"]!=root["version"] or r["room"]!=root["room"] or (same_form and r["head"]!=root["head"]):
            end="scene_or_actor"
            break
        if (not r["head"] or not flag(r,"actorReady") or flag(r,"inputLock") or int(r["sampled"])!=262143
                or int(r["held"])!=int(previous["mask"])):
            end="unavailable"
            break
        foot=int(r["from"]) if flag(r,"ground") else -1
        if flag(r,"ground") and foot<0:
            end="unknown_ground"
            break
        valid=j
        if r["head"]!=previous["head"]:
            switched.append([j,previous["head"],r["head"]])
        off_move+=int(previous["requested"]!="1")
        masked+=int(bool(int(previous["mask"])&~59))
        if previous["requested"]=="1" and int(previous["to"])!=goal:
            off_goal+=1
            if first_goal_shift is None:
                first_goal_shift=j-1
        if foot!=src and departure is None:
            departure=j
        if departure is not None and foot>=0 and (not flag(previous,"ground") or int(previous["from"])!=foot):
            contacts.append([j,foot])
            if foot==goal and arrival is None:
                arrival=j
        previous=r
    canonical=dict(via=contacts,through=valid+int(end=="unknown_ground"),why_stop=end,
           depart=departure,goal_at=arrival,source=src,goal=goal)
    return dict(**canonical,window=interval(canonical,horizon),changes=switched,
        first_goal_shift=first_goal_shift,before_retarget=arrival is not None and (first_goal_shift is None or arrival<=first_goal_shift),
        changed_request_steps=off_goal,other_inputs=masked,without_request=off_move)


def analyze(states,trigger):
    limited=follow(states,trigger,same_form=True)
    if any(limited[k]!=trigger[k]for k in ("window","via","goal_at","depart","through","why_stop")):
        raise ValueError("primary metric changed")
    extended=follow(states,trigger,same_form=False)
    prefix=len(limited["via"])
    if (extended["via"][:prefix]!=limited["via"] or
            extended["window"]["confirmed_until"]<limited["window"]["confirmed_until"]):
        raise ValueError("prefix")
    if extended["window"]["bounds"][0]<limited["window"]["bounds"][0] or extended["window"]["bounds"][1]>limited["window"]["bounds"][1]:
        raise ValueError("impossible bounds")
    return dict(same=limited,player=extended)


def examine(path,trigger):
    t=trigger["tick"]
    by={}
    for row in load(path):
        idx=int(row["tick"])
        if t<=idx<=t+240:
            if idx in by:
                raise ValueError("duplicate")
            by[idx]=row
    return analyze(by,trigger)
