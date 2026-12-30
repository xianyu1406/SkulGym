"""Independent checks of airborne evaluations before any outcome attribution."""
from collections import Counter
import io
import math
import statistics
import struct

from flight_projection import consume
from threat_stream import require

HEAD=struct.Struct("<iqq8i")
FIELDS=("index kind aim jump dash key age deck roof wall spike warning jumped boosted harm "
        "spring edge overrun valid queried complete limited work depth cost estimate score x y").split()
BRANCH=struct.Struct("<iif9i10Bii5f")
KEYS=struct.Struct("<i2f")
MODES=("horizontal","jump","combined")


def eligible(v,known):
    return (known and v["deck"]>=0 and v["key"]>=0 and
            not any(v[k]for k in ("harm","spring","edge","overrun","roof","wall","spike","warning")) and
            bool(v["jumped"])==(v["jump"]>=0) and bool(v["boosted"])==(v["dash"]>=0))


def evaluate_options(options,context,selected):
    index={}
    candidates=[]
    for v in options:
        require(bool(v["valid"])==eligible(v,context["known"]),"eligibility")
        if not v["valid"]:
            continue
        old=index.get(v["deck"])
        if old is None or (v["estimate"],v["index"])<(old["estimate"],old["index"]):
            index[v["deck"]]=v
    def key(x):
        priority=0 if x["deck"]==context["goal"] else 1 if x["deck"]==context["target"] else 2
        return priority,x["estimate"],x["index"]
    order=sorted(index.values(),key=key)
    matched={v["index"]for v in order[:4]}
    require({q["index"]for q in options if q["queried"]}==matched,"shortlist")
    for v in order[:4]:
        if v["complete"]:
            candidates.append(v)
    choice=min(candidates,key=lambda v:(v["score"],key(v)),default=None)
    require(selected==(choice["index"] if choice else -1),"choice")
    return choice,len(index)


def arm(src,index,obs):
    mode,elapsed,hz,n,steps,ground,valid,unique,probes,stopped,pick=consume(src,HEAD)
    require(mode==index and hz>0 and elapsed>=0 and 0<n<=150 and 0<=steps<=120*n
            and 0<=probes<=4 and 0<=ground<=4500*probes and steps+ground<=36000,"effort")
    options=[]
    for j in range(n):
        v=dict(zip(FIELDS,consume(src,BRANCH),strict=True))
        require(j==v["index"] and 0<=v["kind"]<=3 and -1<=v["key"]<64 and 0<=v["age"]<=120,
                "option identity")
        require(all(v[k]in (0,1)for k in ("jumped","boosted","harm","spring","edge","overrun",
                    "valid","queried","complete","limited")),"flag record")
        require(v["jump"]in (-1,0,6,12,18,24) and v["dash"]in (-1,0,6,12,18,24),"action grid")
        require(v["jump"]<0 or mode>=1 and obs["jump"],"no jump authority")
        require(v["dash"]<0 or mode>=2 and obs["dash"],"no dash authority")
        require(v["key"]<0 or (not v["key"] & ~51 and (v["key"]&3)!=3),"initial command")
        require(all(0<=v[k]<=v["age"]for k in ("wall","roof","spike"))and 0<=v["warning"]<=22,"overlap")
        require(0<=v["work"]<=4500 and 0<=v["depth"]<=3,"continuation")
        if v["complete"]:
            require(v["valid"] and v["queried"] and not v["limited"] and v["score"]>=v["cost"] and
                    (v["deck"]==obs["goal"] or v["depth"]>0),"end condition")
        else:
            require(v["score"]==-1,"unsupported reach label")
        options.append(v)
    candidate,total=evaluate_options(options,obs,pick)
    require(total==unique and min(4,unique)==probes and valid==sum(v["valid"]for v in options)
            and steps==sum(q["age"]for q in options) and ground==sum(v["work"]for v in options)
            and stopped==sum(v["limited"]for v in options),"clock balance")
    path=[]
    if candidate:
        path=[consume(src,KEYS)for _ in range(candidate["age"])]
        require(path[0][0]==candidate["key"] and path[-1][1:]==(candidate["x"],candidate["y"]),"endpoints")
        require(all(not(v[0]&~51)and (v[0]&3)!=3 for v in path),"action alphabet")
        for k,bit in (("jump",16),("dash",32)):
            require([i for i,p in enumerate(path)if p[0]&bit]==([candidate[k]] if candidate[k]>=0 else []),"one ability")
    survivors=[q for q in options if q["valid"]]
    outcomes=dict(warmed=n,flown=steps,ground=ground,used=steps+ground,
           active=valid,supports=unique,tested=probes,exhausted=stopped,elapsed=elapsed*1.e6/hz,
           any_target=any(q["deck"]==obs["target"]for q in survivors),
           any_goal=any(q["deck"]==obs["goal"]for q in survivors),
           any_alternate=any(q["deck"] not in (obs["goal"],obs["target"]) for q in survivors),
           recognized=any(v["deck"]==obs["target"]for v in options),
           made=bool(candidate),avoided=not obs["known"],
           original=bool(candidate and candidate["deck"]==obs["target"]),
           goal=bool(candidate and candidate["deck"]==obs["goal"]),
           different=bool(candidate and candidate["key"]!=obs["current"]),
           future_jump=bool(candidate and candidate["jumped"]),
           future_dash=bool(candidate and candidate["boosted"]),
           early_jump=bool(candidate and candidate["jump"]==0),
           early_dash=bool(candidate and candidate["dash"]==0))
    counts=Counter()
    for v in options:
        for k in ("roof","wall","warning","spike","harm","spring","overrun","edge"):
            if v[k]:counts[k]+=1
        if v["deck"]<0:counts["no_observed_contact"]+=1
        if v["jumped"]!=(v["jump"]>=0)or v["boosted"]!=(v["dash"]>=0):counts["not_exercised"]+=1
    return dict(summary=outcomes,trajectory=path,selected=candidate,rows=options,overlaps=dict(counts))


def unpack(blob,q):
    stream=io.BytesIO(blob)
    require(consume(stream,"<i")== (3,), "nested options")
    result={name:arm(stream,j,q) for j,name in enumerate(MODES)}
    require(not stream.read(1),"no trailing outcomes")
    for base,extra in zip(MODES,MODES[1:]):
        a=result[base]["rows"];b=result[extra]["rows"]
        # Shortlist membership can change when new supports are available.
        fields=[k for k in FIELDS if k not in ("queried","complete","limited","depth","work","score")]
        require(len(a)<=len(b) and all(all(v[k]==b[i][k]for k in fields)for i,v in enumerate(a)),
                "different trajectory for the same command policy")
    return result


def summarize(group):
    fields={}
    for k in MODES:
        records=[v["values"][k]["summary"]for v in group]
        counts=Counter()
        for v in group:counts.update(v["values"][k]["overlaps"])
        totals={name:sum(x[name]for x in records)for name in records[0]}if records else {}
        if records:
            totals.update(peak=max(x["used"]for x in records),median_us=statistics.median(x["elapsed"]for x in records),
                          p95_us=sorted(x["elapsed"] for x in records)[math.ceil(.95*len(records))-1],
                          max_us=max(x["elapsed"]for x in records))
        fields[k]=dict(total=totals,rejection_features=dict(counts))
    return dict(n=len(group),groups=fields)


def aligned(item,history):
    p=item["trajectory"]
    exact=0
    for i in range(min(len(p),history["length"])):
        if p[i][0]!=history["buttons"][i]:break
        exact+=1
    return dict(first_difference=exact if exact<min(len(p),history["length"]) else None,
                matched=exact,original_contact=bool(p and p[-1][0]>=0 and item["selected"]["deck"]==history["landing"]),
                proposed_length=len(p),observed_length=history["length"],prefix_error=[
                   math.hypot(p[j][1]-history["x"][j],p[j][2]-history["y"][j])for j in range(exact)])
