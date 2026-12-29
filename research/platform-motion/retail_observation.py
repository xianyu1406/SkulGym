"""Separate a sighting, a quote, an actual interaction, a debit and an observable effect.

Identifiers are comparable only within one process, room and active lifetime.
No absent state or rejected choice is assigned counterfactual value.
"""
from __future__ import annotations
from bisect import bisect_right
from collections import Counter,defaultdict
import gzip,json,math,struct

ACTIONS=2048
WORDS=("frame","room","map","hp","maxHp","bones","gold","darkQuartz","slots","items","skull","nextSkull","essence","inscriptions","chapter","stage")
GENERICS={
 "CollectorReroll":"refresh","Arachne":"awakening","HealthAuxiliaryEquipment":"auxiliary",
 "PurchasableCurrency":"materials","AbilityBuffDisplay":"food",
 "InscriptionSynthesisEquipmentSlot":"inscription","SuperInscriptionBox":"inscription",
 "CleansingObject":"pool","MagicalSlime":"replica",
 "DroppedPotion":"potion","PurchasablePotion":"potion","Potion":"potion"
}


def must(ok,text):
    if not ok:raise ValueError(text)


def family(kind,currency,offer,bill):
    if kind in GENERICS:return GENERICS[kind]
    if kind=="DroppedGear" and bill>0:
        if currency=="DarkQuartz":return "permanent_offer"
        if currency=="Gold":
            return {"Item":"equipment","Weapon":"head","Quintessence":"essence"}.get(offer.partition("|")[0],"other_purchase")
    return None


def seen(raw):
    names=raw.get("objectNames")or []
    bodies=raw.get("objects")or []
    if not names:return []
    must(len(bodies)==len(names)*6,"object order")
    ids=raw.get("objectIds")or []
    prices=raw.get("prices")or []
    curr=raw.get("currency")or []
    values=raw.get("stock")or []
    must(all(len(v)==len(names)for v in (ids,prices,curr,values)),"partial observation")
    z=[]
    for i,k in enumerate(names):
        label=(k or "").partition("/")[0];unit=curr[i]or"";article=values[i]or""
        available=bool(bodies[6*i+2]and bodies[6*i+3])
        g=family(label,unit,article,prices[i])
        if g is None:continue
        z.append(dict(token=ids[i],kind=label,family=g,price=prices[i],unit=unit,offer=article,
                      available=available,interacting=raw.get("interacting")==ids[i]))
    must(len(z)==len({v["token"]for v in z}),"non-unique object")
    return z


def snapshots(folder):
    frames=[];inventory=Counter()
    with gzip.open(folder/"states.jsonl.gz","rb")as f:
        for raw in map(json.loads,f):
            t=raw["frame"]
            must(not frames or t>frames[-1]["frame"],"nonchronological sample")
            inventory.update((v or "").partition("/")[0]for v in (raw.get("objectNames")or []))
            v={k:raw.get(k)for k in WORDS}
            v["seen"]=seen(raw)
            v["shelf"]=sorted(k for k in (raw.get("stock")or [])if k and k.startswith("Item|"))
            frames.append(v)
    return frames,dict(inventory)


def epochs(states):
    previous={};opportunities=[]
    for r in states:
        now={}
        for item in r["seen"]:
            uid=r["room"],item["token"],item["kind"],item["offer"],item["price"],item["unit"]
            if uid in previous:
                pos=previous[uid]
            else:
                pos=len(opportunities)
                opportunities.append(dict(item,room=r["room"],t=r["frame"],last=r["frame"],frames=0,
                   usable=0,usable_ticks=[],quoted=[],attempts=[],map=r["map"],chapter=r["chapter"],stage=r["stage"]))
            v=opportunities[pos]
            v["last"]=r["frame"];v["frames"]+=1;v["usable"]+=int(item["available"])
            if item["available"]:v["usable_ticks"].append(r["frame"])
            item["index"]=pos;now[uid]=pos
        previous=now
    return opportunities


def book(folder):
    path=folder/"decisions.jsonl"
    entries=[]
    if path.is_file():
        with path.open('rb')as f:
            for doc in map(json.loads,f):
                must(not entries or doc["frame"]>=entries[-1]["frame"],"decision order")
                must(all(math.isfinite(float(v["value"]))for v in doc["bids"]),"finite quotes")
                entries.append(doc)
    return entries


def funds(doc,b):
    unit=b.get("currency")or""
    if not unit and b["kind"]=="CollectorReroll":unit="Gold_inferred"
    balance={"Bone":doc.get("bones"),"Gold":doc.get("gold"),"Gold_inferred":doc.get("gold"),
             "DarkQuartz":doc.get("quartz"),"HeartQuartz":doc.get("hearts")}.get(unit)
    cash=b.get("price",-1)
    enough=balance>=cash if balance is not None and cash>=0 else None
    spare=balance-doc["foodReserve"]>=cash if unit.startswith("Gold")and cash>=0 and balance is not None else None
    return unit,balance,enough,spare


def payment(before,after,record):
    if record["price"]<=0:return None
    field={"Gold":"gold","Gold_inferred":"gold","DarkQuartz":"darkQuartz","Bone":"bones"}.get(record["unit"])
    if not field or before.get(field)is None or after.get(field)is None:return None
    return (before[field]-after[field])==record["price"]


def consequence(prior,next_state,record):
    g=record["group"];text=record["action"]
    if g=="refresh":
        x=prior["shelf"];y=next_state["shelf"]
        if len(x)!=4 or len(y)!=4:return None
        return x!=y
    if g in ("equipment","head","essence","permanent_offer"):
        data=record["offer"].split("|")
        if len(data)<2:return None
        if data[0]=="Item":
            return (next_state["items"]or[]).count(data[1])>(prior["items"]or[]).count(data[1])
        if data[0]=="Weapon":return data[1]in (next_state["skull"],next_state["nextSkull"]) and data[1]not in (prior["skull"],prior["nextSkull"])
        if data[0]=="Quintessence":return prior["essence"]!=data[1]==next_state["essence"]
    if g=="materials" and text.startswith("resource Bone "):
        quantity=int(text.split(" ")[-1])
        return next_state["bones"]-prior["bones"]>=quantity>0
    if g=="awakening"and text.startswith("awaken "):
        old={prior["skull"],prior["nextSkull"]};new={next_state["skull"],next_state["nextSkull"]}
        return text[7:]in old-new and bool(new-old)
    if g in ("food","potion"):return next_state["hp"]>prior["hp"]
    if g=="inscription" and prior["inscriptions"]and next_state["inscriptions"]:
        return prior["inscriptions"]!=next_state["inscriptions"]
    return None


def fields(before,b):
    if before is None:return None
    rows=[v for v in before["seen"]if v["token"]==b["id"] and v["kind"]==b["kind"]]
    if len(rows)!=1:return None
    subject=rows[0]
    if subject["offer"]!=(b.get("offer")or""):return None
    if b["kind"]not in ("Arachne","HealthAuxiliaryEquipment")and subject["price"]!=b["price"]:return None
    return subject


def matched_state(d,s):
    return s is not None and d["room"]==s["room"]and d["map"]==s["map"]and d["gold"]==s["gold"] and d["bones"]==s["bones"] and (
        d["items"]or [])==(s["items"]or []) and d["skull"]==s["skull"]and (d["backup"]or"")== (s["nextSkull"]or"")


def evaluate(record,current,states,window_start,until):
    if not (record["button"]and record["identity"]and record["usable"]):
        record["verified"]=False
        return
    debit=outcome=paired=None
    for step in range(window_start,len(states)):
        nxt=states[step]
        if nxt["frame"]>=until or nxt["room"]!=current["room"]or nxt["map"]!=current["map"]:break
        lag=nxt["frame"]-current["frame"]
        must(0<lag<=240,"exposure interval")
        paid=payment(current,nxt,record)
        effective=consequence(current,nxt,record)
        if paid and debit is None:debit=lag
        if effective and outcome is None:outcome=lag
        if paid and effective and paired is None:paired=lag
    record.update(debit=debit,effect=outcome,both=paired,verified=bool(paired is not None or record["price"]==0 and outcome is not None))


def extract(folder):
    ledger=book(folder)
    snapshots0,tally=snapshots(folder)
    snap={r["frame"]:r for r in snapshots0}
    stamps=sorted(snap)
    offers=epochs(snapshots0)
    actions=(folder/"actions.bin").read_bytes()
    must(len(actions)%4==0 and actions,"action tape")
    length=len(actions)//4
    uses=sorted(set(x["frame"] for x in ledger if x["chosen"].startswith("act ")))
    data=[];observed=Counter();missed=[]
    for d in ledger:
        t=d["frame"];selected=d["chosen"]
        must(0<=t<length,"command index")
        key,=struct.unpack_from("<I",actions,4*t)
        first=bisect_right(uses,t)
        stop=min(t+241,uses[first] if first<len(uses)else length+1,length+1)
        current=snap.get(t)
        mode,_,request=selected.partition(" ")
        chosen=[v for v in d["bids"]if v.get("action")==request] if mode in ("plan","act")else []
        if mode=="act"and len(chosen)!=1:
            missed.append(dict(t=t,room=d["room"],name=request,matching=len(chosen),button=bool(key&ACTIONS)))
        for b in d["bids"]:
            raw=b.get("offer")or""
            g=family(b["kind"],b.get("currency")or"",raw,b["price"])
            if not g:continue
            observed[b["kind"]]+=1
            subject=fields(current,b)
            unit,cash,affordable,liquid=funds(d,b)
            if subject is not None:
                v=offers[subject["index"]]
                v["quoted"].append(t)
            matched=len(chosen)==1 and b is chosen[0]
            selected_key=matched and mode=="act"
            alternative=max((v["value"]for v in d["bids"] if v["id"]!=b["id"]),default=None)
            rec=dict(t=t,room=d["room"],map=d["map"],id=b["id"],kind=b["kind"],group=g,unit=unit,offer=raw,
                 action=b["action"],reason=b.get("reason")or"",quoted=b["value"],marginal=b["marginal"],
                 price=b["price"],cash=cash,food=d["foodReserve"],affordable=affordable,available_after_food=liquid,
                 chosen=selected,considered=matched and mode=="plan",committed=selected_key,button=bool(selected_key and key&ACTIONS),
                 observed=subject["index"]if subject is not None else None,usable=bool(subject and subject["available"]),
                 identity=bool(subject and matched_state(d,current)),known_balance=bool(current and current["gold"]==d["gold"]),
                 top_other=alternative,verified=False,chapter=current["chapter"]if current else None,
                 stage=current["stage"]if current else None,slots=tuple(d["slots"]or[]),replacing=b["replace"],extra=b.get("extra")or"")
            if selected_key:
                if subject is not None:offers[subject["index"]]["attempts"].append(t)
                evaluate(rec,current,snapshots0,bisect_right(stamps,t),stop)
            data.append(rec)
    return dict(n=length,memo_count=len(ledger),states=len(snapshots0),unique=offers,proposals=data,
                object_counts=tally,bids=dict(observed),unresolved=missed)


def compose(batch):
    """Each observation block is counted once, even if the ranker logged the same object many times."""
    reps=[];allquotes=[];raw=Counter();bids=Counter();prices=[];unresolved=[]
    for tag,case in batch.items():
        raw.update(case["object_counts"]);bids.update(case["bids"])
        book0=defaultdict(list)
        for x in case["proposals"]:
            val=dict(x,tag=tag)
            allquotes.append(val)
            if x["observed"]is not None:book0[x["observed"]].append(val)
        for idx,sample in enumerate(case["unique"]):
            op=book0[idx]
            definite=[r for r in op if r["identity"]and r["usable"]]
            commits=[r for r in definite if r["committed"]]
            last=definite[-1]if definite else None
            active=bool(sample["usable"])
            enough=bool(any(v["affordable"]is True for v in definite))
            plan=bool(any(v["considered"]for v in definite))
            requested=bool(any(v["button"]for v in commits))
            debit=bool(any(v.get("debit") is not None for v in commits))
            verified=bool(any(v["verified"]for v in commits))
            labels=dict(tag=tag,room=sample["room"],first=sample["t"],last=sample["last"],kind=sample["kind"],
                        family=sample["family"],price=sample["price"],name=sample["offer"],
                        chapter=sample["chapter"],stage=sample["stage"],frames=sample["frames"],active=active,
                        candidate=bool(op),consistent=bool(definite),cash=enough,planned=plan,use=requested,
                        debit=debit,effect=verified,attempt_count=len(commits))
            if last:
                labels["decision"]={k:last[k]for k in ("t","action","price","unit","cash","affordable","available_after_food",
                   "food","chosen","reason","marginal","quoted","top_other","replacing","extra")}
            if labels["family"]=="refresh":
                prices.append(labels)
            reps.append(labels)
        unresolved+= [dict(x,tag=tag)for x in case["unresolved"]]
    groups={}
    keys=set(GENERICS.values())|{"equipment","permanent_offer","head","essence","other_purchase"}
    for g in sorted(keys):
        entries=[x for x in reps if x["family"]==g];quotes=[x for x in allquotes if x["group"]==g]
        fired=[t for t in quotes if t["button"]]
        visible=[r for r in entries if r["consistent"]]
        groups[g]=dict(seen=len(entries),contexts=len({(r["tag"],r["room"])for r in entries}),active=sum(r["active"]for r in entries),
             quoted=sum(r["candidate"]for r in entries),matched=len(visible),funded=sum(r["cash"]for r in visible),
             planned=sum(r["planned"]for r in visible),issued=sum(r["use"]for r in visible),
             debit=sum(r["debit"]for r in visible),effect=sum(r["effect"]for r in visible),
             raw_quotes=len(quotes),explicit=sum(t["committed"]for t in quotes),button=len(fired),
             unmapped=sum(t["observed"]is None for t in quotes),
             not_paired_use=sum(not t["identity"]or not t["usable"]for t in fired),
             rejected_at_last=dict(Counter(t["decision"]["reason"]for t in visible if t["cash"]and not t["use"])),
             submitted_prices=[t["price"]for t in fired],
             paid_replacement_proposals=sum(v["replacing"]>=0 and v["price"]>0 for v in fired))
    per_chapter={}
    for chapter in sorted({str(v["chapter"])for v in prices}):
        seq=[v for v in prices if str(v["chapter"])==chapter]
        valid=[v for v in seq if v["consistent"]]
        per_chapter[chapter]=dict(intervals=len(seq),paired=len(valid),usable=sum(r["active"]for r in seq),
             priced=sorted(v["price"]for v in valid),
             submitted=[v["price"]for v in valid if v["use"]],
             qualified=[v["price"]for v in valid if v["effect"]],
             examples=[dict(t=v["first"],price=v["price"],check=v["decision"],room=v["room"],tag=v["tag"])for v in valid if not v["use"] and v["cash"]])
    return dict(states=sum(q["states"]for q in batch.values()),steps=sum(q["n"]for q in batch.values()),episodes=len(batch),
        decisions=sum(q["memo_count"]for q in batch.values()),raw_objects=dict(raw),quote_kinds=dict(bids),families=groups,
        by_chapter=per_chapter,rows=reps,ambiguous=unresolved)
