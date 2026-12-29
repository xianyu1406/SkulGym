"""Describe post-failure options without taking a later goal or command as evidence of benefit."""
from collections import Counter,defaultdict
from jump_witness import flag,rise,difference,separation,require
from command_receipts import Context
from movement_stages import records
from air_handover import read_table
from joint_evidence import distribution

MISSING=-2147483648
PIPE=("nav","fight","core","clearance","recovery","protect","retime","resolve","instant","passage","finish","spend","contact","issued")
WINDOW=24


def stage_inputs(play):
    frames=records(play)
    for f,v,o in zip(frames,read_table(play/"key-stages.tsv"),read_table(play/"outcomes.tsv"),strict=True):
        require(f["t"]==int(v["tick"])==int(o["tick"]) and f["room"]==int(v["room"])==int(o["room"]),"stage order")
        f.update(actor=int(o["actor"]),fights=int(v["fights"]),nav=int(v["navCount"]),
                 choices={k:int(v[k])for k in PIPE if int(v[k])!=MISSING})
        require(f["choices"]["issued"]==f["key"],"stage delivery")
        require(("nav"in f["choices"])==(f["nav"]>0) and ("fight"in f["choices"])==(f["fights"]>0),"request channels")
    return frames


def readiness(f,kind,model):
    if not f["body_live"] or f["held"]&16 or f["key"]&~3 or flag(f,"transformed"):
        return None
    if flag(f,"ground"):
        if kind=="air_jump" or f["floor"]<0 or (kind=="drop" and not (f["deck"]&1)):
            return None
    elif kind!="air_jump" or not flag(f,"capacity") or f["used"]<0 or f["capacity"]<=f["used"]:
        return None
    q=model.estimate(Context(flag(f,"block"),f["stage"]))
    if q.probability<.8 or q.observations<3:
        return None
    return q.probability


def opportunity(frames,t,kind,model,horizon=WINDOW):
    a=frames[t]
    trajectory=[];disengage=None;new_enemy=None;changed=None
    first_press=same=next_jump=lost=first_ready=strict=force=damage=land=other=release=None
    focused=(a["actor"]!=0 and a["fight"])
    maintained=focused
    terminal="window";prior=a;seen=0
    for age in range(1,horizon+1):
        if t+age>=len(frames):
            terminal="end"
            break
        f=frames[t+age];cut=separation(a,f)
        if cut or prior["key"]!=f["held"]:
            terminal=cut or "readback"
            break
        seen=age
        if f["taken"]>a["taken"]and damage is None:damage=age
        if (f["land"]>a["land"] or not flag(a,"ground")and flag(f,"ground"))and land is None:land=age
        if changed is None and (f["version"]!=a["version"] or flag(f,"ground")!=flag(a,"ground")
                or (flag(a,"ground") and f["floor"]!=a["floor"])):changed=age
        if not f["held"]&16 and release is None:release=age
        if not f["actor"]or not f["fight"]:
            if disengage is None:disengage=age
            maintained=False
        elif f["actor"]!=a["actor"]:
            if new_enemy is None:new_enemy=age
            maintained=False
        if f["actor"]!=a["actor"] and lost is None:lost=age
        delta=difference(f,prior)
        if delta:
            if next_jump is None:next_jump=age
            if kind in delta and same is None:same=age
            if any(name!=kind for name in delta)and other is None:other=age
        if first_press is None and rise(f):first_press=age
        if force is None and f["key"]&~27:force=age
        score=None
        if first_press is None and next_jump is None:
            score=readiness(f,kind,model)
            if score is not None:
                if first_ready is None:first_ready=age
                if maintained and changed is None and strict is None:strict=age
        trajectory.append(dict(age=age,eligible=score is not None,locked=flag(f,"block"),current=maintained,
            stable=changed is None,clear=f["key"]&~3==0,extra=bool(f["key"]&~27)))
        prior=f
    return dict(observed=seen,termination=terminal,target=focused,target_lost=lost,detached=disengage,
        target_changed=new_enemy,ground_change=changed,first_press=first_press,first_event=next_jump,
        repeat_kind=same,other_kind=other,land=land,released=release,extra_command=force,hurt=damage,
        opportunity=first_ready,held_goal=strict,history=trajectory)


def diagnose(frames,trials,model):
    requests={e["t"]:e for e in trials}
    require(set(requests)=={f["t"]for f in frames if rise(f)},"all requested jumps")
    choices=[];stages=Counter();categories=Counter()
    for t,f in enumerate(frames):
        if f["held"]&16:
            stages["held"]+=1
            continue
        active=[key for key,mask in f["choices"].items() if mask&16]
        for k in active:stages[k]+=1
        if not active:
            categories["no_request"]+=1
            continue
        source=requests.get(t)
        if source is None:
            status="withdrawn"
        elif source["accepted"]:
            status="triggered" if source["expected"]else "different"
        elif source["event"] in ("multiple","unclassified"):
            status="ambiguous"
        elif source["event"]in ("none","replaced"):
            status="inactive"
        else:
            status="cut"
        categories[status]+=1
        rec=dict(t=t,group=status,stage=f["stage"],eligible=flag(f,"valid"),focus=f["actor"]!=0,
                pursuit=f["fight"],route=f["nav"]>0,first=active[0],phases=active)
        if source:
            rec.update(kind=source["expecting"],outcome=source["event"])
        if status=="inactive":
            rec["after"]=opportunity(frames,t,source["expecting"],model)
        choices.append(rec)
    # A held input cannot create another leading edge.
    require(sum(categories.values())+stages["held"]==len(frames),"progress partition")
    return dict(categories=dict(categories),signals=dict(stages),cases=choices)


def followup(items):
    ended=[r["after"]for r in items if "after"in r]
    result=dict(n=len(ended),same_actor=sum(r["target"]for r in ended),stable=distribution([r["held_goal"]for r in ended if r["held_goal"]is not None]),
       early=distribution([r["opportunity"]for r in ended if r["opportunity"]is not None]),
       terminal=dict(Counter(r["termination"]for r in ended)))
    fields=("target_lost","target_changed","ground_change","first_press","first_event","repeat_kind","other_kind","extra_command","hurt","released","land","opportunity","held_goal")
    result["stats"]={name:sum(x[name] is not None for x in ended)for name in fields}
    result["without_repeat"]=sum(x["held_goal"]is not None and x["first_press"]is None for x in ended)
    result["uninterrupted"]=sum(x["held_goal"]is not None and (x["extra_command"] is None or x["extra_command"]>x["held_goal"]) for x in ended)
    result["hurt_after_offer"]=sum(x["held_goal"]is not None and x["hurt"]is not None and x["hurt"]>x["held_goal"]for x in ended)
    result["by_stage"]=dict(Counter(x["stage"]for x in items if "after"in x))
    result["by_origin"]=dict(Counter(str((x["route"],x["pursuit"]))for x in items if "after"in x))
    return result
