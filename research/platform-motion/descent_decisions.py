"""Compare one changed motion law under identical captured queries, not replayed gameplay."""
import struct
from collections import Counter
from air_handover import read_table
from flight_projection import consume
from joint_binary import read_tape,motion
from jump_witness import require
from joint_evidence import distribution

ROUTE=struct.Struct("<3BifiiB8i5f")
FIELDS=("valid complete boundary depth score key work limit source target action branch second boost delay duration departure aim x cost lane").split()
ITEM=struct.Struct("<7i5f")
OPTIONS="id path mask first window floor clipped cost x y risk loss".split()
MODES=("selected","inc","joint","attack","safe")


def one_plan(src):
    meta=dict(zip(FIELDS,consume(src,ROUTE),strict=True))
    require(all(meta[k]in (0,1)for k in ("valid","complete","boundary","limit"))and meta["work"]>=0,"solver fields")
    if meta["valid"]:
        require(meta["key"]>=-2 and meta["target"]>=0 and meta["duration"]>=0,"physical plan")
    return meta


def branch(src):
    selected,nominal,stable=consume(src,"<2iB")
    require(stable in (0,1),"decision")
    choices={}
    for role in MODES:
        m=dict(zip(OPTIONS,consume(src,ITEM),strict=True))
        require(motion(m["path"],0)==m["mask"]and 1<=m["first"]<=23 and 0<=m["window"]<=22,"first action")
        choices[role]=m
    require(selected==choices["selected"]["id"]and nominal==choices["joint"]["id"],"binding")
    return dict(choices,chosen=selected,preferred=nominal,stable=stable)


def link_ground(r,v):
    require(r["tick"]==int(v["tick"])and r["room"]==int(v["room"])and r["version"]==int(v["version"]),"route clock")
    a,b=r["old"],r["new"]
    aligned=bool(a["valid"]and b["valid"]and min(a["key"],b["key"])>=0)
    if aligned:
        require(a["source"]==r["from"]==b["source"],"departure")
    return dict(r,aligned=aligned,old_uses_drop=bool(a["valid"]and a["action"]==2),
        new_uses_drop=bool(b["valid"]and b["action"]==2),changed_plan=a!=b,
        availability=a["valid"]!=b["valid"],key_change=aligned and a["key"]!=b["key"],
        support_change=aligned and a["target"]!=b["target"],observed=int(v["final"])&59,
        old_observed=aligned and (int(v["final"])&59)==a["key"],
        new_observed=aligned and (int(v["final"])&59)==b["key"],
        duration_change=aligned and a["duration"]!=b["duration"])


def compare(q,before,after,possible,mask):
    current=q["result"]
    require(before["chosen"]==q["units"][current["selected"]]["id"]and
        before["preferred"]==q["units"][current["nominal"]]["id"]and before["stable"]==current["stable"],"original solve")
    deck=q["body"]["floor"]
    can=bool(q["life"]["canJump"]and deck>=0 and q["geometry"]["decks"][deck]["thin"])
    require(can==possible,"same availability")
    for role in ("inc","joint","attack","safe"):
        old=before[role]
        ref=q["options"][role]
        require(all(old[k]==ref[k]for k in OPTIONS),"original outcome")
    if not can:require(before==after,"no eligible alternatives")
    a,b=before["selected"],after["selected"]
    if not a["mask"]&8 and not b["mask"]&8 and a["path"]==b["path"]and a["id"]==b["id"]:
        require(a==b,"unrelated path updated")
    is_change=a["mask"]!=b["mask"]
    return dict(t=q["t"],permission=can,actor=before["chosen"]!=after["chosen"],
        implicit=before["preferred"]!=after["preferred"],any=before!=after,decision=a!=b,
        different_key=is_change,old_down=bool(a["mask"]&8),new_down=bool(b["mask"]&8),
        earlier=bool(b["first"]<a["first"]),lower=bool(b["risk"]<a["risk"]),higher=bool(b["risk"]>a["risk"]),
        path=a["path"]!=b["path"],score_delta=b["cost"]-a["cost"],
        observed_old=mask==a["mask"],observed_new=mask==b["mask"],
        inc_change=before["inc"]!=after["inc"],inc_key=before["inc"]["mask"]!=after["inc"]["mask"],
        attack_key=before["attack"]["mask"]!=after["attack"]["mask"],safe_key=before["safe"]["mask"]!=after["safe"]["mask"])


def study(play,path):
    sites=list(read_table(play/"joint-coverage.tsv"))
    actions=[];totals=Counter();changed=[];attempts=0;skipped=0;examples=[]
    with path.open("rb")as src:
        require(src.read(8)==b"SGCHOOS1","unknown output")
        included,=consume(src,"<B")
        require(included==int((play/"solve-inputs.bin").stat().st_size>0),"pair input")
        if included:
            n,attempts,skipped=consume(src,"<3i")
            require(0<=n<=attempts==n+skipped,"pair counts")
            for j in range(n):
                x=dict(zip(("tick","room","version","from","goal","x","y","gx"),consume(src,"<5i3f"),strict=True))
                x["old"]=one_plan(src);x["new"]=one_plan(src)
                actions.append(link_ground(x,sites[x["tick"]]))
        for q in read_tape(play/"joint-inputs.bin"):
            t,room,version,held,winner,down=consume(src,"<5iB")
            require(t==q["t"]and room==q["geometry"]["room"]and version==q["geometry"]["version"]and held==q["prior"]and
                    winner==q["units"][q["base"]]["id"]and down in (0,1),"control identity")
            a,b=branch(src),branch(src)
            mask=int(sites[t]["final"])&59
            v=compare(q,a,b,bool(down),mask)
            totals["n"]+=1
            for label,z in v.items():
                if type(z)is bool:totals[label]+=int(z)
            if v["permission"]:examples.append(v)
            if v["different_key"]or v["actor"]:changed.append(dict(**v,before=a,after=b,issued=mask))
        require(consume(src,"<2i")==(-1,totals["n"]) and not src.read(1),"result count")
    stats=Counter()
    for a in actions:
        stats["n"]+=1
        for k,v in a.items():
            if type(v)is bool:stats[k]+=int(v)
    return dict(controls=len(sites),attempts=attempts,omitted=skipped,platform=actions,cover=dict(stats),
            decisions=dict(totals),examples=examples,changed=changed)
