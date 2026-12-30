"""Independent check of exact-state suffix certificates.

The check proves progress only inside the specified model and on its stated horizon.
"""
from collections import Counter
import io
import struct

from flight_projection import consume
from threat_stream import require

MODES=("fixed","every","period","carry","period_carry")
STOP=("initial","missing","contact","limit")
HEAD=struct.Struct("<7id6i")
ROW=struct.Struct("<13i4B4d3fq")
FIELDS=("age held previous scheduled candidate started landing leap boost key reached paid work "
        "query chosen valid retained before price remaining after x y vy ticks").split()


def audit_run(name,start,trace):
    periodic=name in ("period","period_carry")
    retained=name in ("carry","period_carry")
    clock=-1
    use=-1
    spent=0
    prior=start
    old=None
    for age,x in enumerate(trace):
        require(x["age"]==age and x["before"]==clock and x["ticks"]>=0 and
                all(x[k]in (0,1) for k in ("query","chosen","valid","retained")),"report order")
        require(0<=x["work"]<=36000 and not(x["chosen"]and x["retained"]),"work")
        if age==0:
            require(x["query"] and x["scheduled"]==x["previous"]==-1,"initial solve")
        else:
            require(x["held"]==old["key"] and x["scheduled"]==old["landing"] and old["reached"]<0,
                     "previous choice")
        if x["query"]:
            require((not periodic or age%6==0) and (not age or name!="fixed"),"time grid")
            require((x["price"]>=0)==bool(x["valid"]) and (x["candidate"]>=0)==bool(x["valid"]),"offer type")
            should=bool(x["valid"] and (not retained or clock<0 or x["price"]<clock))
            require(should==bool(x["chosen"]),"selection price")
            require(bool(x["retained"])==(bool(age) and retained and not should),"preserved certificate")
        else:
            require(old is not None and not any(x[k]for k in ("chosen","valid","retained","work","ticks")),"no refresh")
        if x["key"]<0:
            require(age==len(trace)-1 and x["query"] and not x["valid"] and
                   not x["retained"] and x["key"]==-1 and not x["paid"],"no action")
            break
        if x["chosen"]:
            require(x["remaining"]==x["price"],"accepted proposal")
            use=age
        else:
            require(old is not None and x["remaining"]==clock and x["landing"]==old["landing"] and
                    x["leap"]==old["leap"] and x["boost"]==old["boost"],"unshifted remaining plan")
        require(x["started"]==use and x["landing"]>age and x["landing"]<=age+120,"new horizon")
        action=x["key"]
        require(not action&~51 and action&3!=3 and
           bool(action&16)==(age==x["leap"])and bool(action&32)==(age==x["boost"]),"planned ability")
        paid=1+2*int(bool(action&16))+8*int(bool(action&32))
        require(x["paid"]==paid and x["after"]==x["remaining"]-paid and x["after"]>=0,"charged stage")
        if retained or name=="fixed":
            require(x["remaining"]<=prior and x["after"]<=prior-1,"decreasing value")
            require(x["after"]+spent+paid<=start,"finite completion cost")
        require((x["reached"]>=0)==(x["landing"]==age+1),"first contact")
        old=x
        spent+=paid;clock=x["after"];prior=clock
    return spent


def read_case(data,meta):
    stream=io.BytesIO(data)
    hz,n=consume(stream,"<qi")
    require(hz>0 and n==len(MODES),"scenario set")
    outputs={}
    for _ in range(n):
        mode,code,arrival,support,key,jump,dash,bound,deck,steps,queries,work,spent,length=consume(stream,HEAD)
        require(0<=mode<n and MODES[mode]not in outputs and 0<=code<len(STOP) and 0<length<=120,
                "unique arm and timing")
        name=MODES[mode]
        history=[dict(zip(FIELDS,consume(stream,ROW),strict=True))for _ in range(length)]
        require(audit_run(name,bound,history)==spent and sum(z["work"] for z in history)==work and
            sum(z["query"] for z in history)==queries and sum(z["key"]>=0 for z in history)==steps,"summary")
        require((deck>=0)==(code==2) and (steps==0)==(code==0) and
           (code!=2 or deck==history[-1]["reached"]) and (code!=3 or steps==120),"termination")
        require(history[0]["held"]==meta["held"] and history[0]["key"]==key,"initial key")
        if steps:
            require((arrival,support,jump,dash,bound)==(history[0]["landing"],history[0]["candidate"],
               history[0]["leap"],history[0]["boost"],history[0]["remaining"]),"initial route")
        if name in ("fixed","carry","period_carry") and steps:
            require(code in (2,3),"lost feasible plan")
        outputs[name]=dict(stop=STOP[code],arrival=arrival,support=support,key=key,jump=jump,dash=dash,
             bound=bound,deck=deck,steps=steps,queries=queries,work=work,spent=spent,elapsed_us=sum(r["ticks"]for r in history)*1e6/hz,log=history)
    require(not stream.read(1),"trailing output")
    return outputs


def link(trial,earlier):
    choice=earlier["selected"]
    for k,row in trial.items():
        if not choice:
            require(row["bound"]==-1 and row["steps"]==0 and row["stop"]=="initial","empty reference")
            continue
        require(row["support"]==choice["deck"] and row["arrival"]==choice["age"] and row["key"]==choice["key"] and
             row["jump"]==choice["jump"] and row["dash"]==choice["dash"] and row["bound"]==choice["score"],"reference anchor")
        if k=="fixed":
            require([v["key"] for v in row["log"]]==[s[0]for s in earlier["trajectory"]],"old command tape")
            require([(v["x"],v["y"])for v in row["log"][1:]]==[(s[1],s[2])for s in earlier["trajectory"][:-1]],
               "old positions")
    return True


def movements(record):
    log=record["log"]
    result=Counter()
    for prev,x in zip(log,log[1:]):
        if not x["query"]:continue
        if not x["valid"]:result["no_candidate"]+=1
        if x["key"]<0:continue
        if x["retained"]:result["held"]+=1
        if x["chosen"]:result["accepted"]+=1
        if x["remaining"]>x["before"]:result["more_cost"]+=1
        if x["landing"]>prev["landing"]:result["postponed"]+=1
        if x["landing"]<prev["landing"]:result["earlier"]+=1
        for field in ("leap","boost"):
            if prev[field]>=x["age"] and x[field]>prev[field]:
                result[field+"_later"]+=1
            if prev[field]>=x["age"] and x[field]<x["age"]:
                result[field+"_lost"]+=1
    return dict(result)


def analyze(records):
    def sum_mode(k):
        all_rows=[v[k] for v in records]
        events=[v for v in all_rows if v["bound"]>=0]
        landed=[v for v in events if v["stop"]=="contact"]
        before=[v["arrival"]for v in landed]
        counts=Counter()
        for h in events:counts.update(movements(h))
        return dict(cases=len(all_rows),plans=len(events),stops=dict(Counter(v["stop"]for v in all_rows)),
                  steps=sum(v["steps"]for v in landed),initial_steps=sum(before),
                  delayed=sum(v["steps"]>v["arrival"]for v in landed),
                  late_support=sum(v["deck"]!=v["support"]for v in landed),
                  launched=sum(any(x["key"]>=0 and x["key"]&16 for x in v["log"])for v in events),
                  surged=sum(any(x["key"]>=0 and x["key"]&32 for x in v["log"])for v in events),
                  with_delay=sum(bool(movements(v).get("leap_later") or movements(v).get("boost_later"))for v in events),
                  events=dict(counts),computations=sum(v["queries"]for v in all_rows),
                  work=sum(v["work"]for v in all_rows),elapsed_us=sum(v["elapsed_us"]for v in all_rows))
    return {k:sum_mode(k)for k in MODES}
