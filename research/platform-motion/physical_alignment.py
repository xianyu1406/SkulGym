"""Check alignment with actual player controls. Offline branches were never sent to the client."""
from collections import Counter
from joint_binary import HORIZON, motion
from air_handover import read_table
from post_input import PIPE, MISSING
from jump_witness import require


def direct(stage):
    require(int(stage["issued"])>=0 and int(stage["core"])>=0,"incomplete controller record")
    masks={k:int(stage[k])&59 for k in PIPE if int(stage[k])>=0}
    require(all(int(stage[k])>=0 or int(stage[k])==MISSING for k in PIPE),"unknown stage marker")
    chain=[k for k in PIPE[2:]if k in masks]
    changed=[b for a,b in zip(chain,chain[1:]) if masks[a]!=masks[b]]
    return dict(nav=int(stage["navCount"]),fight=int(stage["fights"]),values=masks,changed=changed)


def follow(tick, context, actions, stage, rows, body):
    original=context["keys"]
    masks=direct(stage)
    require(masks["values"]["issued"]==context["observed"] and
            int(stage["issued"])==context["applied"]==int(actions[tick]["mask"]), "final motion")
    start=rows.get(tick)
    sizes=[0]*4
    changes=[];visits=[];ceiling=[]
    damage=0.;hurt=0.
    n=0;stop="complete"
    for j in range(HORIZON):
        i=tick+j
        if i+1>=len(actions):
            stop="end"
            break
        pre,post=actions[i],actions[i+1]
        if pre["room"]!=post["room"] or pre["version"]!=post["version"]:
            stop="geometry"
            break
        if int(post["held"])!=int(pre["mask"]) or int(post["sampled"])!=262143:
            stop="command"
            break
        prior,next0=rows.get(i),rows.get(i+1)
        if not start or not prior or not next0:
            stop="missing"
            break
        if prior["head"]!=next0["head"]or prior["room"]!=next0["room"]or prior["version"]!=next0["version"]:
            stop="actor_or_scene"
            break
        if int(next0["held"])!=int(prior["mask"]) or next0["actorReady"]!="1" or next0["inputLock"]!="0":
            stop="blocked"
            break
        if prior["ceiling"]=="0" and next0["ceiling"]=="1":
            ceiling.append(j+1)
        if prior["ground"]=="0" and next0["ground"]=="1":
            visits.append([j+1,int(next0["from"])])
        if prior["requested"]==next0["requested"]=="1" and prior["to"]!=next0["to"]:
            changes.append(j+1)
        for k,arm in enumerate(context["acts"]):
            if sizes[k]==j and (int(pre["mask"])&59)==motion(arm["selected"]["path"],j):
                sizes[k]+=1
        damage=float(post["dealt"])-float(actions[tick]["dealt"])
        hurt=float(post["taken"])-float(actions[tick]["taken"])
        n+=1
    return dict(t=tick,phase=masks,keys=original,observed=context["observed"],issued=int(stage["issued"]),
                initial=body["baseId"],choice=body["proposedId"],final=body["actualId"],
                span=n,reason=stop,interrupted=changes,landing=visits,contact=ceiling,
                actual_damage=damage,actual_hurt=hurt,agreement=sizes)


def reconstruct(play, sample, decisions):
    seq=list(read_table(play/"outcomes.tsv"))
    keys=list(read_table(play/"key-stages.tsv"))
    steering={int(x["tick"]):x for x in read_table(play/"steering.tsv")}
    nominated=[r for r in read_table(play/"nomination.tsv")]
    candidates={int(r["tick"]):r for r in nominated}
    require(len(seq)==len(keys)==24000 and len(candidates)==len(nominated),"one controller stream")
    require((play/"nomination-mode.txt").read_text("utf-8-sig").strip()=="control" and
            all(r["mode"]=="control"and r["actualSlot"]==r["baseSlot"]and r["actualId"]==r["baseId"]
                for r in nominated), "observed proposals were not interventions")
    require(all(int(a["tick"])==j==int(b["tick"]) and a["room"]==b["room"]and a["mask"]==b["issued"]
        for j,(a,b) in enumerate(zip(seq,keys,strict=True))),"all final receipts")
    detailed=[]
    for row in decisions:
        t=row["t"]
        require(t in candidates,"no nomination trace")
        if not row["distinct"] and not any(v["actor"]for v in row["pairs"].values()):
            continue
        observer=candidates[t]
        q=follow(t,row,seq,keys[t],steering,observer)
        q.update(sample=sample,actor=[x["chosen"] for x in row["acts"]],
                 any_actor=any(v["actor"]for v in row["pairs"].values()))
        detailed.append(q)
    return dict(rows=detailed,proposals=len(nominated),alternate=sum(x["baseId"]!=x["proposedId"] for x in nominated))


def summarize(rows):
    observations=[s for s in rows if len(set(s["keys"]))>1]
    def pool(vals):
        return dict(n=len(vals),same_core=sum(q["keys"][0]==q["phase"]["values"]["core"]for q in vals),
           same_final=sum(q["keys"][0]==q["observed"]for q in vals),
           matches_alternative=sum(q["keys"][0]!=q["observed"]and q["observed"] in q["keys"][1:]for q in vals),
           staged=sum(bool(q["phase"]["changed"]) for q in vals),
           updates=dict(Counter(k for q in vals for k in q["phase"]["changed"])),
           multiple_nav=sum(q["phase"]["nav"]>1 for q in vals),
           same_first_three=sum(q["agreement"][0]>=3 for q in vals),
           complete=sum(q["span"]==HORIZON for q in vals),
           stopped=dict(Counter(q["reason"]for q in vals)),
           hit=sum(q["actual_damage"]>0 for q in vals),hurt=sum(q["actual_hurt"]>0 for q in vals),
           ceiling=sum(bool(q["contact"])for q in vals),landing=sum(bool(q["landing"])for q in vals),
           changed_goal=sum(bool(q["interrupted"])for q in vals))
    changes={name:pool([q for q in rows if q["keys"][k]!=q["keys"][0]])for k,name in enumerate(("reference","signal","stop","both"))if k}
    return dict(all=pool(observations),branches=changes,by_actor=pool([q for q in rows if q["any_actor"]]),
        actor_and_key=pool([q for q in observations if q["any_actor"]]))
