"""Independently reconstruct the samples available to the controller at each solve."""
from __future__ import annotations

from collections import defaultdict
import math
import struct

from air_handover import read_table,digest
from dash_path import path


def need(ok,what):
    if not ok:
        raise ValueError(what)


def flag(r,k):
    need(r[k] in ("0","1"),"boolean "+k)
    return r[k]=="1"


def real(x):
    z=struct.unpack("<f",struct.pack("<f",float(x)))[0]
    need(math.isfinite(z),"coordinate")
    return z


def consent(frames,start,tape):
    r=frames.get(start)
    need(r is not None,"missing issued dash")
    initial=int(r["facing"])
    if (not flag(r,"motorSample") or not r["head"] or not flag(r,"dash") or flag(r,"evade") or
        r["action"]=="Dash" or abs(initial)!=1 or int(r["held"])&32):
        return None
    x=real(r["x"])
    previous=r;landed=flag(r,"ground");suspended=0;points=[]
    dy=not landed
    for k in range(1,61):
        u=frames.get(start+k)
        if u is None:
            if start+k<len(tape):
                raise ValueError("gap during feedback")
            return None
        key=tape[start+k-1]
        if (not flag(u,"motorSample") or any(r[m]!=u[m]for m in ("head","room","seenGraph")) or
            int(u["held"])!=key or flag(u,"left") or flag(u,"right") or flag(u,"ceiling") or
            real(r["damageTaken"])!=real(u["damageTaken"]) or key&~35 or
            (k>1 and key&32 and not int(previous["held"])&32)):
            return None
        landed |= flag(u,"ground")
        if u["action"]!="Dash":
            if len(points)<5 or not 1<points[-1]<7:
                return None
            return dict(t=start,through=start+k,form=r["head"],action=len(points),ground=flag(r,"ground"),
                        grounded_at=0 if landed else None,suspended=0 if landed else suspended,x=points)
        if dy and (flag(u,"ground") or abs(real(real(u["y"])-real(previous["y"])))>real(.005)
                      or abs(real(real(u["vy"])/60))>real(real(.05)/60)):
            dy=False
        if dy:suspended+=1
        point=real(initial*real(real(u["x"])-x))
        prior=points[-1] if points else 0.
        if real(point-prior)<real(-.05) or real(point-prior)>real(1.1):return None
        points.append(point);previous=u
    return None


def difference(a,b):
    need(len(a)==len(b),"curve length")
    x=max((abs(v-w)for v,w in zip(a,b)),default=0.)
    need(x<.00002,"trajectory mismatch")
    return x


def audit(folder,kind):
    raw=(folder/"actions.bin").read_bytes()
    tape=[x[0]for x in struct.iter_unpack("<I",raw)]
    starts={j for j,b in enumerate(tape) if b&32 and (j==0 or not tape[j-1]&32)}
    wanted={t+j for t in starts for j in range(61)}
    mode=(folder/"dash-mode.txt").read_text("utf-8-sig").strip()
    need(mode==kind and mode in ("apply","observe"),"arm")
    calls=list(read_table(folder/"dash-use.tsv"));times=[int(v["tick"]) for v in calls]
    need(times==sorted(set(times))and set(times)>=starts,"decision rows")
    need((folder/"solve-inputs.bin").read_bytes()[:8]==b"SGROUT03","planner schema")
    wanted.update(times)
    frames={};last=-1
    for r in read_table(folder/"steering.tsv"):
        t=int(r["tick"])
        need(last<t<len(tape) and int(r["mask"])==tape[t],"tape")
        last=t
        if t in wanted:frames[t]=r
    learned=[v for t in sorted(starts)if (v:=consent(frames,t,tape))]
    points=list(read_table(folder/"dash-samples.tsv"))
    need(len(points)==len(learned),"sample count "+str((len(points),len(learned))))
    error=0
    for a,b in zip(learned,points):
        signed=(int(b["start"]),int(b["tick"]),b["actor"],int(b["duration"]),int(b["hold"]))
        need(signed==(a["t"],a["through"],a["form"],a["action"],a["suspended"]),
             "learned response "+str((signed,a["t"],a["action"],a["suspended"])))
        error=max(error,difference(a["x"],list(map(real,b["curve"].split(",")))))
    counts=0;used=0;covered=0;decisions=0;selected=0
    support=defaultdict(list);previous=0;ready=[]
    for v in calls:
        t=int(v["tick"]);r=frames[t]
        need(int(v["control"])==tape[t] and v["room"]==r["room"]and v["actor"]==r["head"],"forecast context")
        n=int(v["requests"])
        need(n>=0 and (n>0 or tape[t]&32),"empty decision")
        while previous<len(learned) and learned[previous]["through"]<t:
            q=learned[previous];support[q["form"]].append(q);previous+=1
        need(int(v["learned"])==previous+int(previous<len(learned)and learned[previous]["through"]==t),"online count")
        expect=path(support[v["actor"]])
        relevant=expect is not None and n>0
        need(flag(v,"used")==bool(kind=="apply" and relevant),"treatment activation")
        counts+=n
        if expect is not None:
            sources=list(map(int,v["from"].split(",")))
            need(sources==expect["history"]and int(v["duration"])==expect["duration"]and
                 int(v["hold"])==expect["hold"],"forecast horizon")
            error=max(error,difference(expect["x"],list(map(real,v["curve"].split(",")))))
            covered+=n
            used+=n if flag(v,"used")else 0
            decisions+=int(bool(n))
            if t in starts:ready.append(t)
            if t in starts and n:selected+=1
        else:
            need(not v["curve"]and not v["from"] and not int(v["hold"])and not int(v["duration"]),"unearned curve")
    return dict(controls=len(tape),issued=len(starts),measurements=len(learned),vertical=sum(r["suspended"]>0 for r in learned),
                requests=counts,eligible=covered,active=used,ready_dashes=ready,decisions=decisions,
                eligible_and_issued=selected,max_error=error,inputs={k:digest(folder/k) for k in
                ("steering.tsv","actions.bin","dash-use.tsv","dash-samples.tsv","dash-mode.txt","solve-inputs.bin")})
