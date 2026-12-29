"""Isolate price and replacement costs on revealed items; never forecast hidden stock."""
from collections import Counter, defaultdict

from shelf_calibration import must, f32, identity, stock_items

GRADES = ("Common","Rare","Unique","Legendary")


def catalog(reference):
    index=defaultdict(list)
    for s in reference["items"]:
        tag,*attributes=s.split("|")
        must(tag and len(attributes)==3 and attributes[-1] in GRADES, "catalog row")
        index[tag].append(s)
    must(len(reference["costs"])==20 and len(reference["shares"])==20 and
         len(reference["weights"])==len(reference["uplift"])==len(reference["items"]),"catalog dimensions")
    return index


def score(budget, price, rate, margin, replace):
    if price is None or price<=0:
        return None
    if price>budget:
        return False
    if margin is None:
        return None
    return f32(f32(margin-(4 if replace else 0))-f32(rate*price))>0


def any_success(group):
    if any(x is True for x in group):
        return True
    if not group or any(x is None for x in group):
        return None
    return False


def annotate(source, row, initial, revealed, reference):
    col=catalog(reference)
    old=Counter(initial["items"] or [])
    names=Counter(s.split("|")[0] for s in initial["slots"] if s)
    must(old==names and sum(old.values())==row["slots"],"annotated inventory")
    must(initial["room"]==revealed["room"]==row["room"] and initial["frame"]==row["t"] and
         revealed["frame"]==row["revealed"] and row["wallet"]-row["price"]==revealed["gold"],"reveal")
    before={identity(q) for q in stock_items(initial)}
    current=stock_items(revealed)
    must(len(current)==len({q["token"]for q in current})==4,"revealed stock")
    chapter=int(row["chapter"][-1])
    must(1<=chapter<=5 and initial["chapter"]==row["chapter"],"known chapter")
    receipt=row["exposure"]["checked"]
    checked={v["id"]:v for v in receipt["goods"]} if receipt else {}
    model=row["model"]
    items=[]
    for item in current:
        title=item["offer"].split("|")
        must(len(title)==5 and title[0]=="Item" and title[-1] in GRADES,"item metadata")
        name=title[1];label="|".join(title[1:])
        quality=GRADES.index(title[-1])
        band=quality*5+chapter-1
        known=label in col.get(name, [])
        supported=bool(reference["costs"][band]>0 and reference["shares"][band]>0)
        basis=reference["costs"][band] if supported else None
        bid=checked.get(item["token"])
        tags={"actual_flat":None,"estimate_flat":None,"actual_replacing":None,"estimate_replacing":None}
        if bid:
            must((bid["id"],bid["price"],bid["offer"])==identity(item),"identity")
        if bid and model:
            missing=bid["marginal"] is None
            for key,p in (("actual",item["price"]),("estimate",basis)):
                for penalty, penalty_applies in (("flat", True),("replacing",None if missing else bid["replace"]>=0)):
                    tags[key+"_"+penalty]=score(model["cash"],p,model["rate"],bid["marginal"],penalty_applies)
            if bid["positive"] is not None:
                must(tags["actual_flat"]==(bid["positive"]>0),"consistency with previous rule")
        detail=dict(token=item["token"],label=label,band=band,quality=title[-1],price=item["price"],basis=basis,
            original=identity(item) in before, possessed=bool(old[name]), catalog=known, same_name=name in col,
            has_prior=bool(supported and known and not old[name]), delta=item["price"]-basis if basis else None,
            value=bid["marginal"] if bid else None, quote=bid["recommended"] if bid else None, outcome=tags)
        items.append(detail)
    marks={k:any_success([q["outcome"][k]for q in items])for k in tags}
    must(marks["actual_flat"]==row["target"]["utility"] or row["target"]["utility"] is None, "actual event")
    return dict(source=source,t=row["t"],chapter=chapter,profile=[*(initial["slots"]or[]),initial["skull"],initial["nextSkull"]],
         projection=marks,items=items,candidate=row["target"]["recommended"],fresh=row["target"]["new_sale"],
         probability=model["probability"] if model else None,observed=bool(receipt),cash=row["wallet"]-row["price"])


def both(rows, a, b):
    pairs=[(v["projection"][a],v["projection"][b])for v in rows]
    fully=[(x,y)for x,y in pairs if x is not None and y is not None]
    return dict(n=len(fully),missing=len(rows)-len(fully),a=sum(x for x,_ in fully),b=sum(y for _,y in fully),
                only_a=sum(x and not y for x,y in fully),only_b=sum(y and not x for x,y in fully))


def group(rows):
    items=[q for row in rows for q in row["items"]]
    known=[v["delta"] for v in items if v["delta"] is not None]
    return dict(n=len(rows),items=len(items),slots_scored=sum(x["value"] is not None for x in items),
        users=len({r["source"] for r in rows}),profiles=len({tuple(q["profile"])for q in rows}),
        label_counts=dict(Counter(q["quality"] for q in items)),exact=sum(x["catalog"] for x in items),
        same_name=sum(x["same_name"] for x in items),possessed=sum(x["possessed"] for x in items),
        has_prior=sum(x["has_prior"] for x in items),repeated=sum(x["original"]for x in items),
        quoted=sum(v["observed"]for v in rows),price=dict(n=len(known),total=sum(known),mean=sum(known)/len(known)if known else None,
                absolute=sum(abs(x) for x in known)/len(known) if known else None,
                low=min(known,default=None), high=max(known,default=None)),
        varying_price=both(rows,"actual_flat","estimate_flat"),
        varying_slot=both(rows,"actual_flat","actual_replacing"),
        considered=both(rows,"estimate_flat","estimate_replacing"))


def unroll(groups):
    rows=[q for observed in groups for q in observed]
    return dict(total=group(rows),chapters={str(c):group([q for q in rows if q["chapter"]==c])
                   for c in sorted({q["chapter"] for q in rows})})
