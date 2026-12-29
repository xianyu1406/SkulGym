"""A missing transformation-only signal cannot establish that normal actors cannot jump."""
from __future__ import annotations
from collections import Counter
import struct
from air_handover import FULL,read_table,digest
from joint_binary import motion,read_tape,match
from joint_evidence import table,final_choice,distribution


def require(x,label):
    if not x:raise ValueError(label)


def classify(t,tape,pose):
    key=tape[t];a=pose.get(t);b=pose.get(t+1)
    row=dict(t=t,issued=key,measured=a is not None,still_held=bool(t and tape[t-1]&16),access=int(a["jump"])if a else None)
    if key&~27:return dict(row,status="other_buttons")
    if t+1>=len(tape):return dict(row,status="end")
    if a is None or b is None:return dict(row,status="gap")
    for s in (a,b):
        if s["actorReady"]!="1"or s["inputLock"]!="0"or int(s["sampled"])!=FULL:return dict(row,status="locked")
    require(int(a["mask"])==key and int(b["mask"])==tape[t+1],"intent")
    if int(b["held"])!=key:return dict(row,status="unconfirmed")
    if a["room"]!=b["room"]or a["version"]!=b["version"]:return dict(row,status="scene")
    if a["head"]!=b["head"]:return dict(row,status="form")
    before=a["ground"]=="1";after=b["ground"]=="1"
    dy=float(b["y"])-float(a["y"])
    upward=(not after and dy>0 and float(b["vy"])>0)
    air=int(b["air"])>int(a["air"])
    row.update(form=a["head"],room=int(a["room"]),floor=int(a["from"]),full=True,dx=float(b["x"])-float(a["x"]),dy=dy,
      depart=before and not after,rising=upward,air_increment=air,roof=b["ceiling"]=="1",
      boundary=before,velocity=float(b["vy"]),earlier=float(a["vy"]))
    if before and key&8:kind="descending"if not after and dy<0 else "not_down"
    elif before:kind="lift"if upward else "not_up"
    else:kind="air_rise"if upward and air else "air_other"
    return dict(row,status=kind)


def responses(play):
    keys=[s[0]for s in struct.iter_unpack("<I",(play/"actions.bin").read_bytes())]
    starts=[i for i,k in enumerate(keys)if k&16 and (not i or not keys[i-1]&16)]
    pick={j for k in starts for j in (k,k+1)}
    points={};indications=Counter()
    for row in read_table(play/"steering.tsv"):
        t=int(row["tick"])
        require(t<len(keys)and int(row["mask"])==keys[t],"visible input")
        indications["frames"]+=1;indications["yes"]+=int(row["jump"])
        if t in pick:points[t]=row
    rows=[classify(t,keys,points)for t in starts]
    known=[r for r in rows if r.get("full")]
    return dict(n=len(starts),all_keys=sum(bool(k&16)for k in keys),samples=dict(indications),
      status=dict(Counter(r["status"]for r in rows)),full=len(known),departures=sum(r["depart"]for r in known),
      motion_with_negative_flag=sum(r["status"]in ("lift","descending","air_rise")and r["access"]==0 for r in known),
      first_rises=[v for v in rows if v["status"]in ("lift","descending","air_rise")][:6],examples=rows)


def reconcile(snapshot,shadow,r):
    match(snapshot,shadow)
    require(int(r["tick"])==snapshot["t"]and r["form"]==snapshot["form"]and
           int(r["room"])==snapshot["geometry"]["room"] and r["version"]==shadow["version"],"anchor")
    raw=snapshot["body"];on=raw["floor"]>=0
    can=not (snapshot["prior"]&16)and (on or raw["airLeft"]>0)
    require(int(r["oldFlag"])==int(snapshot["life"]["canJump"])and int(r["newFlag"])==int(can),"availability")
    require(int(r["support"])==raw["floor"]and int(r["air"])==raw["airLeft"],"body")
    require(int(r["groundJumps"])==3*int(on and can) and int(r["airJumps"])==3*int(not on and can),"launch count")
    lower=on and snapshot["geometry"]["decks"][raw["floor"]]["thin"]
    require(int(r["drops"])==3*int(lower and can),"down opportunity")
    require(int(r["oldChoices"])*3==int(shadow["calls"]),"original count")
    require(int(r["newChoices"])==3+int(r["dashes"])+int(r["drops"])+int(r["airJumps"])+int(r["groundJumps"]),"new count")
    start=final_choice(shadow)
    require(r["oldId"]==shadow["selected"]and r["oldPath"]==shadow[start+"Path"]and r["oldKey"]==shadow[start+"Mask"],"old ranking")
    for mode in ("old","new"):
        require(int(r[mode+"Id"])in {e["id"]for e in snapshot["units"]}and r[mode+"Source"]==shadow["chosen"],"actor")
        require(motion(int(r[mode+"Path"]),0)==int(r[mode+"Key"]),"first action")
        if r[mode+"Id"]!=r[mode+"Source"]:
            require(int(r[mode+"Unanimous"])==1 and not int(r[mode+"Lethal"])and not int(r[mode+"Unpriced"])and
                    int(r[mode+"Terrain"])<=int(r[mode+"IncTerrain"])and float(r[mode+"Risk"])<=float(r[mode+"IncRisk"]),"safety")
    changed=r["newId"]!=r["oldId"];jump=bool(int(r["newKey"])&16)
    require(not jump or can,"held or unavailable")
    if jump:
        require(not int(r["newKey"])&8 or lower,"drop at an invalid support")
        if int(r["landing"])>=0:require(1<=int(r["firstAt"])<=88,"contact")
    return dict(t=snapshot["t"],holder=raw["floor"],actor=changed,profile=r["oldPath"]!=r["newPath"],
        input=r["oldKey"]!=r["newKey"],same_target=r["oldIncPath"]!=r["newIncPath"],same_input=r["oldIncKey"]!=r["newIncKey"],
        old_enabled=bool(int(r["oldFlag"])),was_jump=bool(int(r["oldKey"])&16),enabled=can,added=int(r["newChoices"])-int(r["oldChoices"]),
        prior=int(r["oldChoices"]),now=int(r["newChoices"]),earlier=snapshot["prior"],high=on and can,air=not on and can,
        down=bool(lower and can),jump=jump,up=jump and not int(r["newKey"])&8 and on,air_jump=jump and not on,
        drop=jump and bool(int(r["newKey"])&8),grounded=on,more_risk=float(r["newRisk"])>float(r["oldRisk"]),
        less_risk=float(r["newRisk"])<float(r["oldRisk"]),difference=int(r["newWindow"])-int(r["oldWindow"]),
        contact=int(r["firstAt"]),support=int(r["landing"]),stable=jump and int(r["landing"])>=0,
        returned=jump and on and int(r["landing"])==raw["floor"],wall=int(r["wall"]),ceiling=int(r["ceiling"]),hazard=int(r["static"]),
        nominal=int(r["newUnanimous"]),form=snapshot["form"])

def summarize(rows):
    counted=("actor","profile","input","same_target","same_input","old_enabled","was_jump","enabled","added","prior","now",
        "high","air","down","jump","up","air_jump","drop","more_risk","less_risk","stable","returned")
    a={k:sum(x[k]for x in rows)for k in counted}
    starts=[x for x in rows if x["jump"]]
    a.update(n=len(rows),forms=len({x["form"]for x in rows}),landed=sum(r["contact"]>0 for r in starts),
      airborne_end=sum(r["contact"]>22 or r["contact"]<0 for r in starts),
      later=sum(22<r["contact"]<=88 for r in starts),
      bump=sum(r["ceiling"]>0 for r in starts),touch_wall=sum(r["wall"]>0 for r in starts),
      static_hazard=sum(r["hazard"]>0 for r in starts),jump_higher_risk=sum(r["more_risk"]for r in starts),
      stable_without_contact=sum(r["stable"] and not (r["ceiling"]or r["wall"]or r["hazard"]or r["more_risk"])for r in starts),
      new_support=sum(r["stable"]and r["grounded"]and not r["returned"]for r in starts),
      changed_window=distribution([z["difference"]for z in starts]),landing_time=distribution([z["contact"]for z in starts if z["contact"]>0]))
    return a


def analyze(play,replay,forecasts):
    actual=responses(play)
    index={r["t"]:r for r in actual["examples"]}
    a=[];overlap=[]
    for snapshot,trial,reference in zip(read_tape(play/"joint-inputs.bin"),table(replay),table(forecasts),strict=True):
        q=reconcile(snapshot,reference,trial)
        t=q["t"]
        q.update(observed=index[t]["status"]if t in index else None)
        if t in index:overlap.append((t,q["observed"],q["jump"],q["old_enabled"]))
        a.append(q)
    require(len(a)>0,"no decisions")
    return dict(controls=actual,coincident=overlap,sample=summarize(a),data=a,
        paths={p.name:digest(p)for p in (play/"joint-inputs.bin",play/"actions.bin",play/"steering.tsv",replay,forecasts)})
