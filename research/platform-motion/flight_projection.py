"""Comparable movement shots starting at game-acknowledged control boundaries."""
from __future__ import annotations

from collections import Counter,defaultdict
from pathlib import Path
import math,struct

from air_handover import read_table, digest
from jump_witness import flag,rise,require,separation,measures
from joint_binary import read_tape, MOTOR
from joint_evidence import distribution
from movement_stages import records

INPUT=struct.Struct("<11i6f")
PREDICTION=struct.Struct("<3f2i")
FLOOR=struct.Struct("<3fi")
FIELDS="walk air launch g drop reach duration observedDash strides leaps".split()
LIMIT=88
VARIANTS=("unfitted","feedback","later_controls")


def number(text):
    val=float(text)
    require(math.isfinite(val),"not finite")
    return val


def geometry(play):
    layouts={};ordered=[];vectors=defaultdict(lambda:dict(segment=[],spike=[]))
    for row in read_table(play/"geometry.tsv"):
        if row["shape"] not in ("segment","spike"):
            continue
        key=(int(row["room"]),int(row["version"]),int(row["tick"]))
        vectors[key][row["shape"]].append(tuple(number(row[k]) for k in "abcd"))
    for row in read_table(play/"graph.tsv"):
        if row["kind"]!="ground":continue
        key=(int(row["room"]),int(row["version"]))
        t=int(row["tick"])
        if key not in layouts:
            layouts[key]=dict(idx=len(ordered),t=t,floors=[],**vectors[(*key,t)])
            ordered.append(key)
        section=layouts[key]
        require(section["t"]==t and len(section["floors"])==int(row["id"]),"unique support order")
        section["floors"].append((number(row["left"]),number(row["right"]),number(row["y"]),int(row["flags"])))
    return ordered,layouts


def pack_scene(buf,order,layouts):
    for room,version in order:
        geometry=layouts[room,version]
        buf.write(struct.pack("<4i",room,version,geometry["t"],len(geometry["floors"])))
        for surface in geometry["floors"]:
            buf.write(FLOOR.pack(*surface))
        for label in ("segment","spike"):
            rows=geometry[label]
            buf.write(struct.pack("<i",len(rows)))
            for row in rows:
                buf.write(struct.pack("<4f",*row))


def encode(frame,layout,forms):
    def bit(value,offset):
        return int(bool(value))<<offset
    f=frame
    ground=flag(f,"ground")
    flags=bit(ground,0)|bit(f["body_live"] and not flag(f,"transformed"),1)|bit(f["wall"],2)
    flags|=bit(f["roof"],3)|bit(f["evade"],4)|bit(f["dash_ready"],5)
    remaining=-1
    if flag(f,"capacity") and f["capacity"]>=0 and f["used"]>=0:
        remaining=max(0,f["capacity"]-f["used"])
    scene=-1
    floor=f["floor"]
    if layout is not None:
        require(layout["t"]<=f["t"],"future map")
        scene=layout["idx"]
        if floor>=0:
            rect=layout["floors"][floor]
            require(ground and all(abs(x-y)<=1.e-4 for x,y in zip(rect,(f["left"],f["right"],f["top"]))),"stale surface")
            # Table stores thin / spring / harm, journal uses thin / harm / spring.
            bits=rect[3]
            converted=bits&1 | ((bits&2)<<1) | ((bits&4)>>1)
            require(f["deck"]==converted,"surface flags")
    else:
        require(floor<0,"ground does not belong to this map")
    return INPUT.pack(f["t"],f["room"],scene,forms[f["form"]],f["key"],f["held"],floor,
                      f["facing"],f["used"] if flag(f,"seen")else 0,remaining,flags,
                      f["x"],f["y"],f["dx"],f["vy"],f["width"],f["height"])


def prepare(play,path,frames):
    order,layout=geometry(play)
    forms={"":0}
    for f in frames:
        if f["form"] not in forms:
            forms[f["form"]]=len(forms)
    with path.open("xb")as out:
        out.write(struct.pack("<8s2i",b"SGAIR003",len(frames),len(order)))
        pack_scene(out,order,layout)
        for i,f in enumerate(frames):
            require(f["t"]==i,"stream order")
            out.write(encode(f,layout.get((f["room"],f["version"])),forms))
    return dict(clock=len(frames),forms=len(forms)-1,layouts=len(order),data=digest(path),groups={str(k):[a["t"],a["idx"]]for k,a in layout.items()})


def consume(stream,fmt):
    layout=struct.Struct(fmt)if isinstance(fmt,str)else fmt
    raw=stream.read(layout.size)
    require(len(raw)==layout.size,"truncated projection")
    q=layout.unpack(raw)
    require(all(math.isfinite(x) for x in q),"malformed projection")
    return q


def replay(path,frames,variants=VARIANTS,magic=b"SGOUT003"):
    projections={};dynamics={};status=Counter()
    with path.open("rb")as f:
        require(f.read(8)==magic and consume(f,"<ii")== (LIMIT,len(frames)),"run length")
        for tick,a in enumerate(frames):
            require(consume(f,"<i")== (tick,),"clock heads")
            values=consume(f,MOTOR)
            dynamics[tick]=dict(zip(FIELDS,values,strict=True))
            reason,=consume(f,"<i")
            require(0<=reason<=4 and (reason>0)==rise(a),"projection coverage")
            status[str(reason)]+=1
            if reason!=4:continue
            projections[tick]={}
            for kind in variants:
                nodes=[]
                for j in range(LIMIT):
                    x,y,vy,surface,marks=consume(f,PREDICTION)
                    require(-1<=surface and 0<=marks<64,"predicted pose")
                    nodes.append(dict(x=x,y=y,vy=vy,surface=surface,wall=bool(marks&1),
                          roof=bool(marks&2),launch=bool(marks&4),drop=bool(marks&8),
                          dash=bool(marks&16),hazard=bool(marks&32)))
                projections[tick][kind]=nodes
        require(consume(f,"<ii")==(-1,len(projections))and not f.read(1),"unexpected record")
    return projections,dynamics,dict(status)


def motor_check(play,dynamics):
    n=0;differences=Counter();worst=defaultdict(float);examples=[]
    for plan in read_tape(play/"joint-inputs.bin"):
        n+=1
        x=plan["dynamics"];pred=dynamics[plan["t"]]
        for k in FIELDS:
            if pred[k]!=x[k]:
                differences[k]+=1
                worst[k]=max(worst[k],abs(pred[k]-x[k]))
                if len(examples)<10:
                    examples.append([plan["t"],k,pred[k],x[k]])
    return dict(n=n,different=dict(differences),worst=dict(worst),examples=examples)


def compare_geometry(play):
    import struct
    _,scenes=geometry(play)
    seen=set();counts=Counter()
    for v in read_tape(play/"joint-inputs.bin"):
        scene=v["geometry"];key=(scene["room"],scene["version"])
        if key in seen:continue
        seen.add(key)
        if key not in scenes:
            counts["missing"]+=1
            continue
        x=scenes[key]
        require(x["t"]<=v["t"],"scene came later")
        deck=[(f["left"],f["right"],f["y"],int(f["thin"])+2*int(f["pad"])+4*int(f["harm"]))for f in scene["decks"]]
        for a,b,fmt,label in ((deck,x["floors"],FLOOR,"floors"),
               (scene["segments"],x["segment"],struct.Struct("<4f"),"segments"),
               (scene["hazards"],x["spike"],struct.Struct("<4f"),"hazards")):
            counts[label+"_total"]+=1
            counts[label+"_equal"]+=int(len(a)==len(b) and all(fmt.pack(*i)==fmt.pack(*j)for i,j in zip(a,b)))
    return dict(observed=len(seen),counts=dict(counts))


def compare_path(frame,t,q,nodes,actual):
    start=frame[t]
    known=q["first"]
    landing=next((i+1 for i,p in enumerate(nodes) if p["surface"]>=0),None)
    observed=frame[t+known]if known else None
    first=nodes[landing-1]if landing else None
    terminal=known is not None and observed["floor"]>=0 and observed["version"]==start["version"]
    support=bool(terminal and first is not None and first["surface"]==observed["floor"])
    touched=bool(first is not None and landing<LIMIT and nodes[landing]["surface"]==first["surface"])
    chain=frame[t+1:t+1+q["duration"]]
    contact=landing or LIMIT
    # Report collisions by the earlier of touchdown and the observation cut.
    visible=min(len(chain),contact)
    both=len(chain)
    at={}
    for k in (1,6,12,22):
        if k>both:continue
        x=nodes[k-1]
        y=chain[k-1]
        at[str(k)]=dict(dx=abs(x["x"]-y["x"]),dy=abs(x["y"]-y["y"]),
                        distance=math.hypot(x["x"]-y["x"],x["y"]-y["y"]),
                        ground=(x["surface"]>=0)==flag(y,"ground"))
    return dict(first=landing,surface=first["surface"]if first else None,reference=known,
        known=terminal,reference_floor=observed["floor"]if known else None,
        exact=support,close=support and abs(landing-known)<=3,
        stable_contact=touched,expected_stable=q["stable"],
        both_stable=bool(support and touched and q["stable"]==1),
        time_error=abs(landing-known)if landing and known else None,
        signed=landing-known if landing and known else None,
        x_error=abs(first["x"]-observed["x"])if known and landing else None,
        y_error=abs(first["y"]-observed["y"])if known and landing else None,
        ceiling=any(r["roof"]for r in nodes[:visible]),real_ceiling=any(r["roof"]for r in chain[:visible]),
        wall=any(r["wall"]for r in nodes[:visible]),real_wall=any(r["wall"]for r in chain[:visible]),
        marked=any(r["hazard"]for r in nodes[:contact]),delivered=bool(nodes[0]["launch"]or nodes[0]["drop"]),
        physical_event=actual,curve=at)


def measured(paths,frames,events):
    rows=[]
    for idx in events:
        if not idx["accepted"]:continue
        q=idx["followup"];t=idx["t"];source=frames[t]
        keys=[r["key"]for r in frames[t:t+q["duration"]]]
        observed=[r for r in frames[t:t+q["duration"]+1]]
        revisions={r["version"]for r in observed}
        no_action=not any(k&~27 for k in keys) and not q["later_event"] and q["later_press"]is None
        uninterrupted=all(k==(keys[0]&3)for k in keys[1:])
        intact=all(abs(r["width"]-source["width"])<.03 and abs(r["height"]-source["height"])<.04 for r in observed)
        no_scene=len(revisions)==1
        selected=bool(idx["expected"]and idx["instant"] and no_action and uninterrupted and intact and no_scene and q["first"]is not None)
        cases={}
        for model,nodes in paths.get(t,{}).items():
            cases[model]=compare_path(frames,t,q,nodes,idx["event"])
        rows.append(dict(t=t,kind=idx["event"],observed=q["first"],no_extra=no_action,constant=uninterrupted,
                same_body=intact,same_scene=no_scene,correct_event=idx["expected"],instant=idx["instant"],form=idx["form"],
                source=idx["start"],target=q["floor"],measurable=bool(q["first"] and no_scene and q["floor"]>=0),
                proposed=t in paths,primary=selected,models=cases))
    return rows


def score(values):
    def stat(name):
        return distribution([x[name]for x in values if x[name]is not None])
    possible=[r for r in values if r["known"]]
    def confusion(k):
        return dict(tp=sum(r[k] and r["real_"+k] for r in values),
                    fp=sum(r[k] and not r["real_"+k] for r in values),
                    fn=sum(not r[k] and r["real_"+k] for r in values),
                    tn=sum(not r[k] and not r["real_"+k] for r in values))
    curve={}
    for lag in ("1","6","12","22"):
        points=[i["curve"][lag]for i in values if lag in i["curve"]]
        curve[lag]={k:distribution([s[k]for s in points])for k in ("distance","dx","dy")}
        curve[lag]["agree"]=sum(x["ground"]for x in points)
    return dict(n=len(values),known=len(possible),missing=sum(r["first"]is None for r in values),
            sound=sum(x["delivered"]for x in values),exact=sum(x["exact"]for x in possible),
            close=sum(x["close"]for x in possible),steady=sum(x["both_stable"]for x in possible),
            steady_reference=sum(x["expected_stable"]==1 for x in possible),
            time_error=stat("time_error"),signed=stat("signed"),x_error=stat("x_error"),y_error=stat("y_error"),
            ceiling=confusion("ceiling"),wall=confusion("wall"),curve=curve)


def aggregate(cases,variants=VARIANTS):
    subsets=dict(all=cases,primary=[c for c in cases if c["primary"]],
       later_input=[c for c in cases if c["same_scene"] and c["same_body"] and c["no_extra"] and c["instant"] and c["observed"]])
    for kind in LAUNCHES:
        subsets["primary_"+kind]=[s for s in subsets["primary"] if s["kind"]==kind]
    out={}
    for name,group in subsets.items():
        out[name]=dict(n=len(group),with_target=sum(r["measurable"]for r in group),
             no_origin=sum(not r["proposed"]for r in group),
             motion={k:score([c["models"][k]for c in group if c["proposed"]])for k in variants})
    return out


LAUNCHES=("ground_jump","air_jump","drop")
