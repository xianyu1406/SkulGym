"""Account for one committed movement without confusing the previous button with the case's issued key.

The ordinary pre-intervention key is sampled after every other control layer.
No hidden game event or later frame is used to select a request.
"""
from collections import Counter
import io
import math
import struct

from air_handover import digest, read_table
from jump_witness import difference, flag, separation
from observation_packets import need,damage_rows,ground_rows,sign
from live_release import available_health,encode,OTHER,final
from receipt_replay import packet,begins,review,serial,KINDS
from threat_stream import stream

EXTRA = (*OTHER,"release-keys.bin","release-response.tsv")
ACTION = struct.Struct("<3iB")
END = struct.Struct("<5i")


def choices(raw, states):
    n = len(states)
    need(raw[:8]==b"SGONE001" and len(raw)==8+n*ACTION.size+END.size,"pilot length")
    control = []
    changes = []
    for j,(t,base,issued,terminal) in enumerate(ACTION.iter_unpack(raw[8:-END.size])):
        need(t==j and terminal in (0,1) and 0<=base<16384 and issued==states[t]["key"],"actual button")
        if base != issued:
            need(base & ~11 == 0 and issued==24 and not terminal and not states[t]["held"]&16 and
                 t+120<24000 and not changes,"out-of-scope rewrite")
            changes.append(t)
        control.append((base,terminal))
    sentinel,number,offers,edits,finished=END.unpack_from(raw,len(raw)-END.size)
    need(sentinel==-1 and number==n and 0<=finished<=edits==len(changes)<=1 and offers>=edits,"pilot closure")
    return control,changes,offers,finished


def eligibility(t, q, r, actual, used):
    return bool(not used and t+120<24000 and not actual[t][1] and int(q["op"])==2 and
                int(q["planned"])==24 and q["why"]=="review" and r["now"]==actual[t][0])


def application(states, s, needle, pre, edited, finished, records):
    reports=[x for x in records if x["kind"] in ("next","cut")]
    if not edited:
        need(not finished and not reports, "unexpected acknowledgement")
        return None
    t, = edited
    effect, = [q for q in needle if q["closed"]==t]
    receipt, = reports
    a=states[t]
    need(int(receipt["reference"])==t and int(receipt["base"])==pre[t][0] and int(receipt["issued"])==a["key"],
         "submitted receipt")
    if not finished:
        need(t+1==len(states) and receipt["kind"]=="cut","missing confirmation")
        return dict(t=t,label="terminal",adopted=False,observation=0)
    b=states[t+1]
    need(int(receipt["tick"])==t+1 and int(receipt["prior"])==b["held"] and int(receipt["events"])==serial(b) and
         int(receipt["drops"])==b["drop"] and int(receipt["air"])==int(not flag(b,"ground")), "confirmation record")
    read=b["held"]==24 and b["sampled"]==262143
    consistent=not separation(a,b) and a["version"]==b["version"]
    physical=difference(b,a)=={"drop":1} and not flag(b,"ground")
    adopted=bool(int(receipt["adopted"]))
    need(bool(int(receipt["flag"]))==read and (not adopted or (physical and read and consistent and b["body_live"])) and
         bool(receipt["reason"]=="adopted")==adopted, "invalid route suffix")
    reason="full";sampled=0
    first = target = final_goal = left = reverse = touch = return_to_origin = switch = new_goal = None
    turns=0
    direction=sign(a["key"])
    taken=output=0.
    for k in range(1,121):
        if t+k>=len(states):
            reason="end"
            break
        v=states[t+k];old=states[t+k-1]
        cut=separation(a,v)
        if cut or v["version"]!=a["version"] or old["key"]!=v["held"]:
            reason=cut or ("geometry" if v["version"]!=a["version"] else "readback")
            break
        if v["locked"]:
            reason="interaction"
            break
        sampled=k
        taken+=max(0,v["taken"]-old["taken"])
        output+=max(0,v["dmg"]-old["dmg"])
        current=v["floor"] if flag(v,"ground") else -1
        if left is None and (not flag(v,"ground") or current>=0 and current!=effect["source"]):
            left=k
        if left is not None and current>=0 and first is None:
            first=dict(t=k,floor=current)
        if left is not None and current==effect["source"] and return_to_origin is None:
            return_to_origin=k
        if current==effect["target"] and target is None:
            target=k
        if current==effect["goal"] and final_goal is None:
            final_goal=k
        if v["roof"] and not old["roof"] and touch is None:
            touch=k
        steer=s.get(t+k)
        if steer and int(steer["requested"]) and int(steer["to"])>=0 and int(steer["to"])!=effect["goal"] and new_goal is None:
            new_goal=k
        if v["fight"] and v["actor"] and effect["actor"] and v["actor"]!=effect["actor"] and switch is None:
            switch=k
        d=sign(v["key"])
        if k<120 and d and direction and d!=direction:
            turns+=1
            if reverse is None:
                reverse=k
        direction=d or direction
    return dict(t=t,original=pre[t][0],issued=24,acknowledged=read,start=effect["t"],previous_key=a["held"],same=consistent,
              native_drop=physical,adopted=adopted,why=receipt["reason"],origin=effect["source"],wanted=effect["target"],
              goal=effect["goal"],left=left,first=first,arrived=target,goal_at=final_goal,returned=return_to_origin,
              changed_actor=switch,changed_goal=new_goal,ceiling=touch,turns=turns,reverse=reverse,damage=taken,output=output,
              observation=sampled,stop=reason)


def validate_assignment(notices, plan, log, control, changes):
    selected=[]
    need(len(log)==len(notices)==len(plan),"assignment count")
    for n,q,v in zip(notices,plan,log,strict=True):
        t=n["closed"]
        apply=eligibility(t,q,n,control,selected)
        need(t==int(q["tick"])==int(v["tick"])==int(v["reference"]) and
             n["now"]==int(q["current"])==int(v["base"])==control[t][0] and
             n["before"]==int(v["prior"]) and int(v["flag"])==int(apply) and
             int(v["issued"])==(24 if apply else n["now"]), "unregistered decision")
        if apply:
            selected.append(t)
    need(selected==changes,"change coverage")
    return selected


def design(play,dest):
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
    validate_assignment(offers,declarations,decisions,control,changes)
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
        changes=changes,application=effect,seconds=int(tail["work"])/int(tail["total"]))
    return dict(summary=audit,query=limits,inputs={k:digest(play/k) for k in EXTRA},request=digest(dest))
