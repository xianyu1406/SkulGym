"""Map earlier receiver returns to a new decision without moving an input earlier."""
from air_handover import read_table,digest,FULL
from action_outcomes import f32,amount,require,flag


def lookup(hands,states):
    answers={}
    for e in hands:
        j=int(e["tick"])
        if j>=0:
            answers.setdefault(j,[]).append(e)
    known={}
    for j,data in answers.items():
        if j+1>=len(states):continue
        a,b=states[j:j+2]
        if (not int(a["mask"]) & 2048 or not int(a["focus"]) or int(b["sampled"])!=FULL
            or b["held"]!=a["mask"] or a["room"]!=b["room"]):
            continue
        completed=False
        for event in data:
            if event["code"]=="press-out" and event["target"]==a["focus"]:
                completed=True
            elif completed and event["code"]=="press2":
                known[j]=(int(a["room"]),int(a["focus"]),f32(amount(event["seconds"])))
                break
    return known


def decisions(proposals,rows,states,marks,kind):
    require(kind in ("observe","apply"),"arm")
    prior=-60.
    placed=-1
    findings=[]
    latest=-1
    for q,v in zip(proposals,rows,strict=True):
        tick=int(q["tick"])
        require(tick>=latest and tick<len(states),"request order")
        latest=tick
        time=f32(amount(q["now"]))
        checked=states[tick]
        require(all(q[k]==v[k] for k in ("tick","last","previous")) and q["room"]==checked["room"]
                and time==f32(amount(v["clock"])),"agent binding")
        origin=f32(amount(q["original"]))
        require(origin==prior,"previous release")
        previous=int(q["last"])
        hint=marks.get(previous)
        can=bool(hint and placed==previous and previous<tick and
            hint[0]==int(checked["room"]) and time>=hint[2]>origin)
        expected=hint[2] if can else origin
        receipt=(previous,hint[1]) if can else (-1,0)
        require((int(q["ack"]),int(q["object"]))==receipt and f32(amount(q["later"]))==expected,"receiver evidence")
        effective=expected if kind=="apply" else origin
        require(f32(amount(q["effective"]))==effective==f32(amount(v["former"])) and effective>=prior,"origin")
        due=tick-previous>=15 and not int(q["previous"])&2048
        eligible=due and f32(time-prior)>=f32(.209)
        delayed=due and f32(time-expected)>=f32(.209)
        approved=delayed if kind=="apply" else eligible
        require(eligible==flag(q,"before") and delayed==flag(q,"after") and approved==flag(v,"fire")
                and (eligible or not delayed),"cannot accelerate")
        if eligible and not delayed:
            findings.append(dict(tick=tick,source=previous,object=hint[1],onset_gap=time-prior,
                                 since_confirmation=time-expected,applied=kind=="apply"))
        if approved:
            prior=time;placed=tick
    return findings


def audit(folder):
    mode=(folder/"use-mode.txt").read_text("utf-8-sig").strip()
    records=list(read_table(folder/"outcomes.tsv"))
    replies=list(read_table(folder/"hand-events.tsv"))
    proposals=list(read_table(folder/"use-feedback.tsv"))
    actions=list(read_table(folder/"use-requests.tsv"))
    marks=lookup(replies,records)
    rows=decisions(proposals,actions,records,marks,mode)
    return dict(mode=mode,calls=len(actions),receipts=len(marks),differ=len(rows),
         offered=len({r["source"]for r in rows}),details=rows,
         changed=sum(v["applied"]for v in rows),
         proof={k:digest(folder/k) for k in ("use-mode.txt","use-feedback.tsv","hand-events.tsv","use-requests.tsv","outcomes.tsv")})
