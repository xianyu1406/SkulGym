"""Independent validation of the passive on-line air controller against archived counterfactual solves."""
from collections import Counter
import io
import struct

from flight_projection import consume, FIELDS
from joint_binary import MOTOR
from threat_stream import require
from suffix_review import flag, option, read_plan, REASONS

MODES=("free","protected","feedback","reuse")
CODES=("outside","not_ready","eligible","open","continue","gap","budget","absent")
KEYS=("lookup","guard","kept","new","tried","air","ground","reasons","suffix","chosen")
STAGE=struct.Struct("<7i")
HEADER=struct.Struct("<4i2fi4Bi")
COUNTS=struct.Struct("<4iq")
FOOT=struct.Struct("<4i2q")


def quote(r,hz):
    flying,ground,n,limited,elapsed=consume(r,COUNTS)
    require(0<=n<=4 and 0<=limited<=n and 0<=flying<=18000 and 0<=ground<=4500*n and elapsed>=0,"forecast cost")
    return dict(flown=flying,ground=ground,tested=n,exhausted=limited,us=elapsed*1e6/hz,proposal=read_plan(r))


def variant(r,hz):
    if not flag(r):return None
    result=dict(lookup=flag(r),guard=flag(r),kept=flag(r),new=consume(r,"<i")[0],tried=flag(r))
    elapsed,=consume(r,"<q")
    require(elapsed>=0 and (result["tried"]or elapsed==0)and -1<=result["new"]<=1,"renewal cost")
    result.update(us=elapsed*1e6/hz,air=0,ground=0,reasons=[],suffix=None)
    if result["tried"]:
        mask,air,ground=consume(r,"<3i")
        require(0<=mask<1<<len(REASONS)and 0<=air<=120 and 0<=ground<=4500,"recheck")
        result.update(air=air,ground=ground,reasons=[k for j,k in enumerate(REASONS)if 1<<j&mask],
                      suffix=read_plan(r))
        require(bool(result["suffix"])==(mask==0),"usable suffix")
    result["chosen"]=read_plan(r)
    return result


def payload(r,hz):
    require(hz>0,"measurement clock")
    source,target,goal,actor,aim,gx,held,track,jump,dash,known,hazards=consume(r,HEADER)
    require(min(source,target,goal,held)>=0 and 0<=hazards<=80 and (known or not hazards)and
            all(b in (0,1)for b in (track,jump,dash,known)),"observation")
    model=dict(zip(FIELDS,consume(r,MOTOR),strict=True))
    free=quote(r,hz)
    protected=quote(r,hz)if flag(r)else None
    results={name:variant(r,hz)for name in MODES}
    return dict(source=source,target=target,goal=goal,actor=actor,held=held,tracked=bool(track),
                aim=aim,gx=gx,jump=bool(jump),dash=bool(dash),known=bool(known),hazards=hazards,
                model=model,free=free,protected=protected,results=results)


def playback(blob,now):
    memory=io.BytesIO(blob)
    hz,=consume(memory,"<q")
    q=payload(memory,hz)
    require(not memory.read(1),"extra payload")
    return q


def compare(q,reference,state,actor):
    """Check every issued action and candidate, never transfer recorded outcomes to a divergent branch."""
    for k in ("source","target","goal","jump","dash","known","hazards"):
        require(q[k]==state[k],"observation "+k)
    original=reference["extra"]
    require(q["actor"]==actor and q["model"]==reference["parameters"],"measured model")
    require(q["held"]==original["held"] and q["tracked"]==original["tracked"]and
            q["aim"]==original["aim"] and q["gx"]==original["target"],"tracking")
    need=False;work=0;cost=0.
    for k,name in enumerate(("free","protected")):
        seen=q[name]
        require(bool(seen)==(k==0 or need),"extra protected query")
        if not seen:continue
        planned=original["alternatives"][k]
        require(all(seen[f]==planned["summary"][f]for f in ("flown","ground","tested","exhausted")),"same cost")
        require(seen["proposal"]==option(planned),"same proposal and controls")
        if k==0:need=bool(seen["proposal"]and seen["proposal"]["key"]!=state["current"])
        work+=seen["flown"]+seen["ground"];cost+=seen["us"]
    count=Counter()
    for mode,z in q["results"].items():
        baseline=original["results"][mode]
        require(bool(z)==bool(baseline),"censored branch "+mode)
        if not z:continue
        require(all(z[f]==baseline[f]for f in KEYS),"method and route "+mode)
        work+=z["air"]+z["ground"];cost+=z["us"]
        count[mode]+=1
    return dict(work=work,cost=cost,methods=dict(count),additional=int(need))


def scope(rows):
    """Online eligibility. Only the previous accepted record may continue a window."""
    held=None;age=samples=windows=0
    for t,x in enumerate(rows):
        if x is None:code="absent"
        else:
            require(x["t"]==t,"time")
            trigger=x["stage"] in (3,4)
            if not x["eligible"]:code="not_ready" if trigger else "outside"
            elif held and (age>=24 or x["held"]!=held["current"]or
                        any(x[k]!=held[k] for k in ("room","version","head","actor","source","target","goal"))):
                code="gap"
            elif held is None and not trigger:code="eligible"
            elif samples>=256 or (held is None and windows>=64):code="budget"
            else:code="continue"if held else "open"
        accepted=code in ("open","continue")
        confirm=bool(accepted and held and x["actor"] and x["fought"] and held["fought"])
        windows+=code=="open";samples+=int(accepted)
        age=age+1 if accepted else 0
        held=x if accepted else None
        yield code,age,confirm


def journal(file,frames,states):
    histogram=Counter();cost=[];decisions={};intervals=[];spans=Counter()
    with file.open("rb")as r:
        magic=r.read(8)
        hz,=consume(r,"<q")
        require(magic==b"SGFLST01"and hz>0,"header")
        for j,(actual,obs,expected)in enumerate(zip(frames,states,scope(states),strict=True)):
            t,room,version,key,stage,c,age=consume(r,STAGE)
            require(t==actual["t"]==j and room==actual["room"] and key==actual["key"],"original final action")
            require(version==(obs["version"]if obs else -1)and stage==(obs["stage"]if obs else -1),"planning coverage")
            signal,length,confirmed=expected
            require(0<=c<len(CODES)and CODES[c]==signal and age==length,"independent scope at "+str(j))
            histogram[signal]+=1
            if stage in (3,4):spans[str(stage)+"_"+signal]+=1
            if age:
                if age==1:intervals.append(dict(begin=t,n=0,stage=stage))
                intervals[-1]["n"]+=1
                q=payload(r,hz)
                require(q["tracked"]==confirmed,"object evidence")
                decisions[j]=q
            ticks,=consume(r,"<q")
            require(ticks>=0,"sample time")
            cost.append(ticks)
        require(consume(r,"<i")== (-1,),"footer position")
        n,w,m,graphs,setup,total=consume(r,FOOT)
        require(not r.read(1) and len(cost)==n and sum(cost)==total and w==len(intervals)<=64 and
                m==len(decisions)<=256 and graphs>=0 and setup>=0,"terminal ledger")
    return dict(n=n,windows=intervals,counts=dict(histogram),stages=dict(spans),
             samples=m,graphs=graphs,setup_s=setup/hz,seconds=total/hz,hz=hz),decisions,cost
