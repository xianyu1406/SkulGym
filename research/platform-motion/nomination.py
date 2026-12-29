"""Verify the issued actor separately from the raw target rank, actual combat identity, and controls."""
from __future__ import annotations
import struct
from collections import Counter
from joint_evidence import table,digest,distribution
from joint_binary import read_tape
from air_handover import FULL


def require(ok,error):
    if not ok:raise ValueError(error)


def same(x,y):
    return struct.pack("<f",float(x))==struct.pack("<f",float(y))


def bind(inputs,entry,prices,state,mode):
    t=inputs["t"];q=inputs["geometry"]
    require(mode in ("control","bounded") and entry["mode"]==mode,"study arm")
    require(int(entry["tick"])==int(state["tick"])==int(prices["tick"])==t,"controls")
    require(int(entry["room"])==int(state["room"])==int(prices["room"])==q["room"] and
            int(entry["version"])==int(state["version"])==q["version"],"stale")
    require(entry["valid"]==prices["valid"]=="1"and entry["stable"]==prices["limitedStable"],"proposal")
    require(int(entry["work"])>=0 and int(entry["hz"])>0,"clock")
    people={z["id"]:z for z in inputs["units"]}
    base=inputs["units"][inputs["base"]];proposed=people[int(prices["limitedActor"])]
    actual=proposed if mode=="bounded"else base
    require(int(state["choice"])==base["id"]and int(state["choices"])==len(people),"raw choice")
    for key,person in (("base",base),("proposed",proposed),("actual",actual)):
        require(int(entry[key+"Id"])==person["id"]and int(entry[key+"Slot"])==person["slot"],"selected actor")
    for key,name in (("span","span"),("scale","weight"),("risk","limitedRisk"),("incRisk","limitedIncRisk")):
        require(same(entry[key],prices[name]),"score "+key)
    for key,name in (("nominal","Nominal"),("window","Window"),("first","First"),("path","Path"),("forecastMask","Mask"),
                     ("blocked","Blocks"),("incBlocked","IncBlocks")):
        require(int(entry[key])==int(prices["limited"+name]),"path "+name)
    differs=base["id"]!=proposed["id"]
    require(differs==(prices["limitedReason"]=="suggest"),"wrong proposal")
    if differs:
        require(not proposed["hidden"]and int(entry["stable"])and float(entry["risk"])<=float(entry["incRisk"])and
                int(entry["blocked"])<=int(entry["incBlocked"])and prices["limitedDoom"]=="0"and prices["limitedUnpriced"]=="0","risk")
    return dict(t=t,room=q["room"],intent=actual["id"],base=base["id"],proposal=proposed["id"],form=inputs["form"],
        differs=differs,changed=actual["id"]!=base["id"],fought=bool(int(state["fought"])),actor=int(state["actor"]),
        issued=int(state["mask"]),forecast=int(entry["forecastMask"]),prior_forecast=int(entry["incMask"]),
        valid=bool(int(state["sampled"])==FULL and int(state["valid"])),work=int(entry["work"])*1e6/int(entry["hz"]))


def review(play,prices,mode):
    paths=("nomination-mode.txt","nomination.tsv","outcomes.tsv","joint-inputs.bin","actions.bin","steering.tsv")
    require((play/"nomination-mode.txt").read_text("utf-8-sig").strip()==mode,"arm")
    keys=[x[0]for x in struct.iter_unpack("<I",(play/"actions.bin").read_bytes())]
    seen=list(table(play/"outcomes.tsv"))
    require(len(seen)==len(keys)and all(int(a["tick"])==i and int(a["mask"])==keys[i]for i,a in enumerate(seen)),"final stream")
    changes=[];timings=[];all_rows=0;roles=Counter()
    for state,entry,q in zip(read_tape(play/"joint-inputs.bin"),table(play/"nomination.tsv"),table(prices),strict=True):
        t=state["t"]
        r=bind(state,entry,q,seen[t],mode);timings.append(r["work"]);all_rows+=1
        if not r["differs"]:continue
        r["read"]=t+1<len(keys)and int(seen[t+1]["held"])==r["issued"]and int(seen[t+1]["sampled"])==FULL
        r["used"]=r["fought"]and r["actor"]==r["intent"]
        r["intent_match"]=r["forecast"]==r["issued"]&59
        r["observed_change"]=r["changed"]and r["read"]and r["used"]
        roles["offered"]+=1
        for k in ("changed","fought","read","used","observed_change","intent_match"):roles[k]+=int(r[k])
        changes.append(r)
    available={int(q["tick"]) for q in table(play/"steering.tsv")}
    jumps={i for i,key in enumerate(keys)if key&16}
    require(jumps<=available and all(i+1 in available for i in jumps if i+1<len(keys)),"jump gap")
    require(all(all(j in available for j in range(x["t"],min(len(keys),x["t"]+121)))for x in changes),"proposal coverage")
    return dict(mode=mode,controls=len(keys),rows=all_rows,roles=dict(roles),jumps=len(jumps),changes=changes,
        times=distribution(timings),proof={k:digest(play/k)for k in paths},prior=digest(prices),
        scope="Observed actor activation and key readback. A different input under the alternative is not inferred.")
