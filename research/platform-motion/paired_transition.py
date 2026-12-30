"""Control and intervention share availability and a first-opportunity-only budget."""
from collections import Counter
import io
import struct

from air_handover import digest,read_table
from observation_packets import need,damage_rows,ground_rows
from live_release import available_health,encode
from receipt_replay import packet,begins,review,serial,KINDS,ready,known
from single_transition import EXTRA,choices,application
from threat_stream import stream
from jump_witness import flag

FILES=(*EXTRA,"release-arm.bin")


def arm(raw,expected):
    need(expected in ("commit","hold")and raw==b"SGARM001"+bytes([expected=="commit"]),"assignment")


def disposition(command,proposal,base,seen):
    t=command["closed"]
    if base[t][1]:return "terminal"
    if seen:return "used"
    if t+120>=24000:return "short"
    if int(proposal["op"])!=2:return "separate_motion"
    if proposal["why"]!="review":return proposal["why"]
    if command["now"]not in (0,8):return "other_direction"
    if int(proposal["old_leave"])>=0:return "old_motion"
    if int(proposal["planned"])!=24 or int(proposal["new_first"])!=24:return "different_key"
    return "ready"


def verify_eligible(x,q,f):
    t=x["closed"]
    need(known(f)and ready(f,2)and flag(f,"ground") and not f["held"]&16 and
         f["floor"]==x["source"]==int(q["source"])and int(q["new_deck"])==int(q["target"])==x["target"] and
         int(q["known"])==int(q["complete"])==int(q["valid"])==1 and int(q["new_leave"])==1 and
         int(q["new_land"])>0 and all(int(q[k])==0 for k in ("new_warnings","new_wall","new_roof","new_exposed"))
         and t==int(q["tick"])and x["now"]==int(q["old_first"]),"clear physical opportunity")


def check_assignment(notices,declarations,decisions,control,changes,expected,states):
    need(expected in ("commit","hold"),"condition")
    selected=[];entitled=[]
    for x,q,v in zip(notices,declarations,decisions,strict=True):
        t=x["closed"]
        why=disposition(x,q,control,bool(entitled))
        available=why=="ready"
        if available:
            verify_eligible(x,q,states[t])
            entitled.append(t)
        apply=available and expected=="commit"
        need(t==int(q["tick"])==int(v["tick"])==int(v["reference"])and
             x["now"]==int(q["current"])==int(v["base"])==control[t][0]and
             x["before"]==int(v["prior"])==states[t]["held"]and int(v["flag"])==int(apply)and
             int(v["issued"])==states[t]["key"]==(24 if apply else x["now"])and
             int(v["drops"])==states[t]["drop"]and int(v["events"])==serial(states[t])and
             int(v["air"])==int(not flag(states[t],"ground"))and int(v["adopted"])==0 and
             v["reason"]==(expected if available else why),"choice record")
        if apply:selected.append(t)
    need(selected==changes and len(entitled)<=1,"decision coverage")
    return entitled


def design(play,dest,expected):
    arm((play/"release-arm.bin").read_bytes(),expected)
    frames,steer,plans=packet(play)
    keys=(play/"release-keys.bin").read_bytes()
    control,changes,total,finished=choices(keys,frames)
    # At the point of authorization the proposed replacement does not yet
    # exist. Only that instant's proposed key is read from the separate
    # channel. Every earlier sensor, held and issued value remains observed.
    previous=frames.copy()
    for t in changes:
        previous[t]=dict(frames[t],key=control[t][0])
    marks=list(read_table(play/"attempts.tsv"))
    tail=marks.pop()
    need(tail["kind"]=="total" and int(tail["tick"])==len(frames) and int(tail["total"])>0 and int(tail["work"])>=0,
         "counters")
    starts=[t for t,r in enumerate(previous) if begins(r,steer.get(t))]
    need(len(starts)==int(tail["origin"])==len(marks)//2 and len(marks)==2*len(starts), "starts")
    offers=[];census=Counter()
    for i,t in enumerate(starts):
        start,end=marks[2*i:2*i+2]
        j,kind=review(previous,steer,plans,t)
        need(start["kind"]=="new" and end["kind"]=="end" and int(start["tick"])==int(start["origin"])==int(end["origin"])==t
             and int(end["tick"])==j and int(end["status"])==KINDS.index(kind), "release objective or timing")
        for row,k in ((start,t),(end,j)):
            if k<len(frames):
                need(int(row["button"])==control[k][0] and int(row["held"])==frames[k]["held"] and
                     int(row["total"])==serial(frames[k]), "actual movement receipt")
        census[kind]+=1
        if kind=="offer":
            x=frames[t]
            offers.append(dict(t=t,closed=j,delay=j-t,source=x["floor"],target=int(steer[t]["target"]),goal=int(steer[t]["to"]),
                         now=control[j][0],before=frames[j]["held"],actor=x["actor"] if x["fight"] else 0))
    need(len(offers)==total==int(tail["status"]),"case count")
    health=available_health(damage_rows(play/"damage-packets.bin")[0],list(read_table(play/"contact-health.tsv")))
    need(int(tail["button"])==health,"health total")
    obs=list(read_table(play/"release-response.tsv"))
    need(all(r["kind"] in ("choice","next","cut") for r in obs),"unknown response")
    decisions=[r for r in obs if r["kind"]=="choice"]
    declarations=list(read_table(play/"release-observations.tsv"))
    entitled=check_assignment(offers,declarations,decisions,control,changes,expected,frames)
    effect=application(frames,steer,offers,control,changes,finished,obs)
    recorded=play/"release-inputs.bin"
    queries,limits=ground_rows(recorded)
    need(len(queries)==total==limits["attempted"],"missing checkpoints")
    times={a["closed"]for a in offers}
    samples={r["t"]:r for r in stream(play/"threat-inputs.bin",{}) if r["t"] in times}
    buf=io.BytesIO()
    buf.write(struct.pack("<8si",b"SGLIVE01",recorded.stat().st_size))
    buf.write(recorded.read_bytes());buf.write(struct.pack("<i",total))
    for v,q,c in zip(offers,declarations,queries,strict=True):
        t=v["closed"];s=samples[t]
        need(t==c["tick"] and s["key"]==frames[t]["key"] and s["x0"]==c["x"] and s["y0"]==c["y"],"site")
        buf.write(encode(dict(s,key=control[t][0]),q,steer[t],v))
    if dest.exists():
        need(dest.read_bytes()==buf.getvalue(),"existing replay changed")
    else:
        with dest.open("xb")as f:
            f.write(buf.getvalue())
    audit=dict(controls=len(frames),health=health,starts=len(starts),reasons=dict(census),offers=offers,
        changes=changes,eligible=entitled,treatment=expected,application=effect,seconds=int(tail["work"])/int(tail["total"]))
    return dict(summary=audit,query=limits,inputs={k:digest(play/k) for k in FILES},request=digest(dest))
