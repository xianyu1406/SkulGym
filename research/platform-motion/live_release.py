"""Link real issued controls, receipt transitions, solver inputs and measured contact limits."""
from collections import Counter
import io
import math
import struct

from air_handover import digest,read_table
from observation_packets import damage_rows,ground_rows,need
from receipt_replay import packet,begins,review,serial,KINDS,score
from threat_stream import bits,stream,DANGER
from joint_binary import string
from flight_projection import consume

QUERY = struct.Struct("<15i2f")
PATH = struct.Struct("<8i2f")
TRAJECTORY = "first leave land deck roof wall exposed warnings x y".split()
OTHER = ("attempts.tsv","release-observations.tsv","release-inputs.bin","contact-health.tsv")


def f32(value):
    return struct.unpack("<f",struct.pack("<f",float(value)))[0]


def available_health(contacts, reports):
    n = 0
    for p in contacts:
        if p["incoming"]:
            continue
        n += 1
        need(n <= len(reports), "missing measurement")
        v=reports[n-1]
        live,maximum=float(v["current"]),float(v["maximum"])
        need(n == int(v["seq"]) and p["tick"] == int(v["tick"]) and p["victim"] == int(v["victim"]) and
             p["credit"] == float(v["credit"]) and p["raw"] == float(v["raw"]) and
             math.isfinite(live) and math.isfinite(maximum) and p["credit"] == min(p["raw"],max(maximum,1)),
             "target health mismatch")
    need(n == len(reports), "unmatched observation")
    return n


def flow(play):
    frames, steer, plans = packet(play)
    log=list(read_table(play/"attempts.tsv"))
    need(log and log[-1]["kind"]=="total", "missing closure")
    footer=log.pop()
    total=int(footer["origin"])
    starts=[i for i,x in enumerate(frames) if begins(x,steer.get(i))]
    need(int(footer["tick"])==len(frames) and len(starts)==total and len(log)==2*total, "opportunity counts")
    found=[]
    reasons=Counter()
    for index, start in enumerate(starts):
        new,end=log[2*index:2*index+2]
        need((new["kind"],end["kind"])==("new","end") and int(new["origin"])==int(end["origin"])==start,
             "origin")
        time,status=review(frames,steer,plans,start)
        need(time==int(end["tick"]) and int(end["status"])==KINDS.index(status) and
             int(new["tick"])==start and int(new["status"])==0, "response status")
        for j, event in ((start,new),(time,end)):
            if j==len(frames):
                need(status=="end", "unfinished")
                continue
            frame=frames[j]
            need(int(event["button"])==frame["key"] and int(event["held"])==frame["held"]
                 and int(event["total"])==serial(frame), "action counter")
        if status=="offer":
            x=score(frames,steer,start,time,status)
            need(not x["possible_late"] and x["event"] in ("none","replaced"), "issue preceded physical action")
            found.append(x)
        reasons[status]+=1
    health=available_health(damage_rows(play/"damage-packets.bin")[0],list(read_table(play/"contact-health.tsv")))
    need(health==int(footer["button"]) and int(footer["status"])==len(found) and
         0<=int(footer["held"])<=len(frames) and int(footer["total"])>0 and int(footer["work"])>=0, "final totals")
    return dict(controls=len(frames),starts=total,reasons=dict(reasons),offers=found,health=health,
                samples=int(footer["held"]),seconds=int(footer["work"])/int(footer["total"]))


def encode(q, row, current, notice):
    tick=q["t"]
    need(int(row["tick"])==tick==notice["closed"]==int(current["tick"]) and
         int(row["origin"])==notice["t"] and int(row["age"])==notice["delay"], "gate link")
    need(q["held"]==int(row["held"])==notice["before"] and int(row["current"])==notice["now"]==q["key"],
         "unchanged real inputs")
    for field,targ in (("room","room"),("version","version"),("goal","to"),
                       ("source","source"),("target","target"),("op","movement"),("age","age")):
        need(int(row[field])==int(current[targ]), "geometry "+field)
    need(int(current["guided"]) and f32(current["goalX"])==float(row["goalX"]), "current receiver")
    known=bits(q,"collected")
    size=len(q["risk"]) if known else -1
    need(int(row["known"])==known and size==int(row["boxes"]), "hazard counts")
    flags=sum(int(bits(q,k))<<i for i,k in enumerate(("left","right","ceiling")))
    content=QUERY.pack(tick,*(int(row[k]) for k in ("room","version","goal","source","target","op","age","current","held")),
                       flags,*(int(current[k])for k in ("delay","second","boost")),size,
                       f32(current["land"]),f32(current["goalX"]))
    return content+b"".join(DANGER.pack(*r) for r in q["risk"])


def design(play,dest):
    overview=flow(play)
    notices=overview["offers"]
    select={q["closed"] for q in notices}
    entries=list(read_table(play/"release-observations.tsv"))
    raw=play/"release-inputs.bin"
    keep,limits=ground_rows(raw)
    need(len(notices)==len(entries)==len(keep)==limits["attempted"] and not limits["omitted"], "all notifications")
    sensors={r["t"]:r for r in stream(play/"threat-inputs.bin",{}) if r["t"] in select}
    moves={int(r["tick"]):r for r in read_table(play/"steering.tsv") if int(r["tick"]) in select}
    buf=io.BytesIO()
    buf.write(struct.pack("<8si",b"SGLIVE01",raw.stat().st_size));buf.write(raw.read_bytes())
    buf.write(struct.pack("<i",len(notices)))
    for n,query,receipt in zip(notices,entries,keep,strict=True):
        t=n["closed"]
        need(t==receipt["tick"] and sensors[t]["x0"]==receipt["x"] and sensors[t]["y0"]==receipt["y"],
             "actual release position")
        buf.write(encode(sensors[t],query,moves[t],n))
    if dest.exists():
        need(dest.read_bytes()==buf.getvalue(), "unchanged replay data")
    else:
        with dest.open("xb")as g:
            g.write(buf.getvalue())
    return dict(summary=overview,query=limits,inputs={k:digest(play/k) for k in OTHER},request=digest(dest))


def compare_path(f, state, name):
    result=dict(zip(TRAJECTORY,consume(f,PATH),strict=True))
    for k,v in result.items():
        actual=state[name+"_"+k]
        need((float(actual) if k in ("x","y") else int(actual))==v,"path "+name+" "+k)
    return result


def final(play, trial, proof):
    entries=list(read_table(play/"release-observations.tsv"))
    confirmed=[]
    with trial.open("rb")as f:
        need(f.read(8)==b"SGLIVE02" and consume(f,"<i")== (len(entries),), "prediction file")
        need(len(entries)==len(proof["summary"]["offers"]), "count mismatch")
        for row in entries:
            t, depth, dest, op, complete, valid, start, key=consume(f,"<4iBBfi")
            why=string(f)
            need((t,depth,dest,op,complete,valid,key)==tuple(int(row[k])for k in
                ("tick","depth","selected","kind","complete","valid","planned")), "candidate fields")
            need(why==row["why"] and start==float(row["approach"]), "proposal reason")
            old=compare_path(f,row,"old")
            new=compare_path(f,row,"new")
            if why=="review":
                need(old["first"]==int(row["current"]) and int(row["known"]) and complete and valid and
                     new["deck"]==dest==int(row["target"]) and new["first"]==key and key&16 and
                     new["roof"]+new["wall"]+new["exposed"]+new["warnings"]==0, "eligibility")
            confirmed.append(dict(t=t,depth=depth,old=old,fresh=new,goal=int(row["goal"]),op=op,
                                  next=dest,reason=why,decision=key,work=int(row["work"]),us=int(row["micros"])))
        need(consume(f,"<i")==(-1,) and not f.read(1),"reader closure")
    return dict(cases=confirmed,counts=dict(Counter(v["reason"]for v in confirmed)),replay=digest(trial))
