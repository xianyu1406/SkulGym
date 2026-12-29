"""Read local planning inputs independently of C# and retain exact float bits."""
from __future__ import annotations
from pathlib import Path
import math
import struct

MAGIC=b"SGJOIN01"
HORIZON=22
BODY=struct.Struct("<5f5i6B2i")
MOTOR=struct.Struct("<6f4i")
LIFE=struct.Struct("<3f5iB")
UNIT=struct.Struct("<3i9fB")
RISK=struct.Struct("<11f2i")
VALUE=struct.Struct("<6i8f2B")
HEAD=struct.Struct("<BB6i")
DECK=struct.Struct("<3f3B")


def need(ok,msg):
    if not ok:raise ValueError(msg)


def take(stream,n):
    need(0<=n<=16_000_000,"field length")
    a=stream.read(n)
    need(len(a)==n,"incomplete input")
    return a


def values(stream,fmt):
    layout=fmt if isinstance(fmt,struct.Struct)else struct.Struct("<"+fmt)
    data=layout.unpack(take(stream,layout.size))
    need(all(math.isfinite(x)for x in data if isinstance(x,float)),"nonfinite")
    return data


def record(stream,fmt,names,flags=()):
    a=dict(zip(names.split(),values(stream,fmt),strict=True))
    for k in flags:need(a[k]in (0,1),"non-binary field")
    return a


def string(stream):
    size=0
    for i in range(5):
        x,=values(stream,"B")
        size|=(x&127)<<(7*i)
        if x<128:
            need(0<size<=4096,"form length")
            text=take(stream,size).decode("utf8")
            need(not set(text).intersection("\r\n\t"),"form")
            return text
    raise ValueError("unterminated name")


def vector(stream):
    n,=values(stream,"i")
    need(0<=n<=400000 and n%4==0,"geometry size")
    return [values(stream,"4f")for _ in range(n//4)]


def scene(stream):
    room,version,n=values(stream,"3i")
    need(0<=n<40000,"geometry count")
    decks=[record(stream,DECK,"left right y thin pad harm",("thin","pad","harm"))for _ in range(n)]
    need(all(s["left"]<=s["right"]for s in decks),"inverted support")
    return dict(room=room,version=version,decks=decks,segments=vector(stream),hazards=vector(stream))


def paths():
    a=[]
    for d in (0,-1,1):
        for press in (0,16,24):a.append((d,press,0))
        if d:
            for after in (0,1,6,12):a.append((d,32,after))
    return tuple(a)


PATHS=paths()


def motion(path,age):
    need(0<=path<len(PATHS)and 0<=age<HORIZON,"action index")
    d,p,t=PATHS[path]
    return (1 if d<0 else 2 if d else 0)|(p if age==t else 0)


def events(stream):
    need(take(stream,8)==MAGIC,"magic")
    horizon,hz=values(stream,"iq")
    need(horizon==HORIZON and hz>0,"clock")
    n=worlds=0;last=-1;room=None
    while True:
        kind,=values(stream,"B")
        if kind==0:
            need(values(stream,"3i")== (worlds,n,last)and stream.read(1)==b"","footer")
            return
        if kind==1:
            room=scene(stream);worlds+=1;continue
        need(kind==2 and room is not None,"record order")
        t,index,version=values(stream,"3i")
        need(t>last and index==room["room"]and version==room["version"],"changed geometry")
        form=string(stream);prior,base=values(stream,"2i")
        body=record(stream,BODY,"x y vy width height facing floor airLeft dashLeft dashSide canDash wall ceiling launched dropped boosted ignore extraAt",
                    ("canDash","wall","ceiling","launched","dropped","boosted"))
        dynamics=record(stream,MOTOR,"walk air launch g drop reach duration observedDash strides leaps")
        life=record(stream,LIFE,"hp shield reach protectedSteps dashSafety attackDelay trials landed canJump",("canJump",))
        nc,nh,overflow=values(stream,"2iB")
        need(0<nc<=24 and 0<=nh<=80 and overflow in (0,1)and 0<=base<nc,"counts")
        units=[record(stream,UNIT,"id slot deck x y vx vy half height gapX gapY prior hidden",("hidden",))for _ in range(nc)]
        risks=[record(stream,RISK,"x y vx vy w h amount ux uy rx ry start end")for _ in range(nh)]
        elapsed,=values(stream,"q")
        need(elapsed>=0,"timing")
        start=stream.tell()
        head=record(stream,HEAD,"valid stable selected base calls nominal slow fast",("valid","stable"))
        need(head["base"]==base and all(0<=head[k]<nc for k in ("selected","nominal","slow","fast")),"choice bounds")
        predictions={}
        for role in ("joint","inc","attack","safe"):
            plan=record(stream,VALUE,"path actor first window floor clipped risk loss left effort x y cost attackOnly lethal unpriced",("lethal","unpriced"))
            if head["valid"]:
                need(0<=plan["path"]<len(PATHS)and 0<=plan["actor"]<nc,"action bounds")
                need(0<=plan["window"]<=HORIZON and 1<=plan["first"]<=HORIZON+1,"temporal extent")
                plan["id"]=units[plan["actor"]]["id"];plan["mask"]=motion(plan["path"],0)
            predictions[role]=plan
        if head["valid"]:
            need(predictions["joint"]["actor"]==head["nominal"]and predictions["inc"]["actor"]==base,"actor order")
            need(head["selected"]in (head["nominal"],base),"veto")
        last=t;n+=1
        yield dict(t=t,form=form,geometry=room,prior=prior,base=base,body=body,dynamics=dynamics,life=life,
                   units=units,risks=risks,overflow=overflow,elapsed=elapsed,hz=hz,result=head,options=predictions,offset=start)


def read_tape(path):
    with Path(path).open("rb")as stream:
        yield from events(stream)


def match(a,r):
    h=a["result"];target=a["units"][a["base"]]["id"]
    need(int(r["tick"])==a["t"] and int(r["room"])==a["geometry"]["room"]and r["form"]==a["form"]and int(r["version"])==a["geometry"]["version"],"episode")
    need(int(r["chosen"])==target and int(r["choices"])==len(a["units"])and int(r["danger"])==len(a["risks"]),"observations")
    need(all(int(r[k])==h[k]for k in ("valid","calls","stable")),"result")
    if not h["valid"]:return
    for k in ("nominal","slow","fast","selected"):need(int(r[k])==a["units"][h[k]]["id"],"arbiter")
    for key,o in a["options"].items():
        for name,value in o.items():
            if name=="actor":continue
            column=key+name[:1].upper()+name[1:]
            if isinstance(value,int):need(int(r[column])==value,column)
            else:need(struct.pack("<f",float(r[column]))==struct.pack("<f",value),column)
