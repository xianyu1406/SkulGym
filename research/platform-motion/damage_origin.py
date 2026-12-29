"""Reconcile native damage callback fields without inferring a hit from a return flag."""
from __future__ import annotations

import gzip
import json
import math
from collections import Counter,defaultdict
from air_handover import read_table,digest
from movement_inputs import inputs
from injury_windows import effects


def must(v,msg):
    if not v:raise ValueError(msg)


def decode(text):
    z=text.split("|")
    if len(z)!=7 or z[-1]not in ("True","False"):return dict(readable=False)
    try:
        attacker=int(z[1])if z[1]else None
        value=float(z[5])
    except ValueError:
        return dict(readable=False)
    if not math.isfinite(value):return dict(readable=False)
    return dict(readable=True,body=z[0],attacker=attacker,clip=z[2],projectile=z[3],kind=z[4],value=value,returned=z[6]=="True")


def reconcile(rows,amount):
    if rows is None:return "missing_state",None
    if not rows:return "missing_call",None
    if any(not a["readable"]for a in rows):return "format",None
    positive=[r for r in rows if r["value"]>0]
    if not positive:return "nonpositive",None
    if len(positive)!=1:return "ambiguous",None
    item=positive[0]
    if abs(item["value"]-amount)>.0051:return "different_amount",None
    return "unique",item


def prior(ident,room,t,scores,controls,live):
    if not ident:return None
    ranked=[];chosen=[];fighting=[];position=[]
    for j in range(t-1,max(-1,t-23),-1):
        s=controls[j]
        if s["room"]!=room:break
        if ident in scores.get(j,()):ranked.append(t-j)
        if s["choice"]==ident:chosen.append(t-j)
        if s["fought"]and s["actor"]==ident:fighting.append(t-j)
        if ident in live.get(j,()):position.append(t-j)
    return dict(ranked=ranked,chosen=chosen,fighting=fighting,captured=position)


def health(a,b):
    loss=a["hp"]-b["hp"]
    shield=a["shield"]-b.get("shield",a["shield"])
    if loss>0 and shield>0:category="both"
    elif loss>0:category="hp"
    elif shield>0:category="shield"
    else:category="no_net_loss"
    return dict(category=category,hp=loss,shield=shield,known="shield"in b,
       before=[a["hp"],a["shield"]],after=[b["hp"],b.get("shield")])


def summarize(rows):
    total=len(rows);sourced=[r for r in rows if r["classification"]=="unique"]
    def select(items):
        known=[r for r in items if r["prior"]is not None]
        missed=[r for r in items if r["explanation"]!="timed"]
        return dict(n=len(items),amount=sum(x["change"]for x in items),known=len(known),
            different=dict(Counter(x["explanation"]for x in items)),
            visible_actor=sum(bool(r["prior"]["ranked"])for r in known),
            controlled_actor=sum(bool(r["prior"]["fighting"])for r in known),
            previous_actor=sum(1 in r["prior"]["fighting"]for r in known),
            in_snapshot=sum(bool(r["prior"]["captured"])for r in known),
            confirmed=dict(Counter(r["health"]["category"]for r in items)),
            missed=len(missed),unexplained_amount=sum(x["change"]for x in missed),
            missed_known=sum(r["prior"]is not None and bool(r["prior"]["ranked"])for r in missed),
            missed_in_frame=sum(r["prior"]is not None and bool(r["prior"]["captured"])for r in missed))
    return dict(n=total,coverage=dict(Counter(q["classification"]for q in rows)),
        kinds=dict(Counter(q["call"]["kind"]for q in sourced)),
        returned=dict(Counter(str(x["call"]["returned"])for x in sourced)),
        all=select(rows),attributed=select(sourced),projectile=select([x for x in sourced if x["call"]["projectile"]]),
        absent=select([x for x in sourced if not x["call"]["projectile"]]),
        no_actor=select([x for x in sourced if x["prior"]is None]))


def episode(play,prior_labels,units):
    state=inputs(play)
    terminal=json.loads((play/"episode.json").read_bytes())["end"]
    positions={x["t"]:x for x in prior_labels["events"]}
    changes=[x for x in effects(state,terminal)if x["change"]>0]
    must([a["t"]for a in changes]==sorted(positions),"same injury stream")
    calls={};all_records=Counter()
    with gzip.open(play/"states.jsonl.gz","rb")as g:
        for q in map(json.loads,g):
            tick=int(q["frame"]);must(tick not in calls,"duplicate observation")
            if tick in positions:
                must(abs(float(q["taken"])-(state[tick]if tick<len(state)else terminal)["taken"])<.001,"observed cumulative damage")
            a=[decode(r)for r in q.get("hits")or []]
            calls[tick]=a
            for z in a:
                kind="missing"if not z["readable"]else ("positive"if z["value"]>0 else"nonpositive")+"_"+str(z["returned"])
                all_records[kind+("_at_increase"if tick in positions else"_no_increase")]+=1
    narrow={j for t in positions for j in range(max(0,t-22),t)}
    scores=defaultdict(set);live=defaultdict(set)
    for r in read_table(play/"focus-scores.tsv"):
        t=int(r["tick"])
        if t in narrow:scores[t].add(int(r["actor"]))
    for r in read_table(units):
        t=int(r["tick"])
        if t in narrow:live[t].add(int(r["id"]))
    for row in read_table(play/"outcomes.tsv"):
        t=int(row["tick"])
        if t in narrow:
            state[t].update(choice=int(row["choice"]),actor=int(row["actor"]),fought=int(row["fought"]))
    reports=[]
    for e in changes:
        tick=e["t"];sample=positions[tick]
        must(abs(e["change"]-sample["change"])<.001,"amount")
        group,raw=reconcile(calls.get(tick),e["change"])
        previous=prior(raw["attacker"],e["room"],tick,scores,state,live)if raw else None
        reports.append(dict(**e,classification=group,call=raw,prior=previous,explanation=sample["22"]["outcome"],
            observed=calls.get(tick),health=health(state[tick-1],state[tick] if tick<len(state)else terminal)))
    return dict(rows=reports,summary=summarize(reports),callbacks=dict(all_records),
        files={p.name:digest(p)for p in [play/k for k in ("actions.bin","episode.json","states.jsonl.gz","outcomes.tsv","focus-scores.tsv")]+[units]})
