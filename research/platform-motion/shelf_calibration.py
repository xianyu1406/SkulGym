"""Check shelf probability, displayed choices and eventual debit as distinct events."""
from bisect import bisect_right
from collections import Counter
import math
import re
import struct

from retail_observation import must, matched_state

QUOTE = re.compile(r"samples (\d+) / slots (\d+) / expected (\d+\.\d) / cost (\d+\.\d) / useful (\d\.\d\d)")


def f32(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]


def price_of_cash(chapter, stage, cash):
    """Mirror the registered forecast's single-precision valuation."""
    must(1<=chapter<=5 and stage>=0 and cash>=0, "unknown market state")
    if chapter == 5:
        return f32(.00009)
    scale=min(f32(1.75),f32((390+chapter*350)/max(250,cash)))
    base=f32(f32(.0012)+f32(f32(.0158)*scale))
    value=f32(base*(f32(.78) if chapter>=4 else 1))
    return f32(value*(f32(.48) if chapter>=4 and stage>=1 else 1))


def forecast(p, stage):
    matched=QUOTE.fullmatch(p["extra"] or "")
    if not matched:
        return None
    samples,slots=int(matched[1]),int(matched[2])
    expected,cost,probability=map(float,matched.groups()[2:])
    chapter=p["chapter"]
    must(samples>=12 and slots==4 and 0<=probability<=1 and chapter[-1:].isdigit(),"forecast format")
    cash=p["cash"]-p["food"]-p["price"]
    rate=price_of_cash(int(chapter[-1]), stage, cash)
    product=f32(rate*p["price"])
    must(abs(cost-product)<=.051 and abs(p["marginal"]+product-expected)<=.051,"inconsistent estimate")
    return dict(count=samples,slots=slots,expected=expected,cost=cost,price_scaled=product,
                probability=probability,rate=rate,cash=cash)


def stock_items(snapshot):
    return [v for v in snapshot["seen"] if v["available"] and v["family"]=="equipment" and
            v["unit"]=="Gold" and v["price"]>0 and v["offer"].startswith("Item|")]


def identity(item):
    return (item["token"],item["price"],item["offer"])


def same_bag(document, state):
    return (matched_state(document,state) and
            tuple(document["slots"] or [])==tuple(state["slots"] or []))


def shortlist(document, items, funds):
    """Inspect four *actual* offers. Keep lack of a quote different from a low score."""
    detail=[]
    for item in items:
        uid,price,offer=identity(item)
        candidates=[b for b in document["bids"] if b["id"]==uid and b["price"]==price and
                    b["kind"]=="DroppedGear" and b["offer"]==offer and b["currency"]=="Gold"]
        if len(candidates)!=1:
            return None
        bid=candidates[0]
        affordable=price<=document["gold"]
        saved=price<=document["gold"]-document["foodReserve"]
        if not affordable:
            must(bid["reason"]=="insufficient" and bid["value"]<=0,"unexpected unaffordable quote")
        positive = None
        if funds is not None:
            # A shelf forecast uses a flat four-point discount. The downstream
            # purchase option has its own reserve, replacement and combination checks.
            if price>funds["cash"]:
                positive=0.
            elif affordable:
                positive=max(0.,f32(f32(bid["marginal"]-4)-f32(funds["rate"]*price)))
        detail.append(dict(id=uid,offer=offer,price=price,reason=bid["reason"],marginal=bid["marginal"] if affordable else None,
                           quoting=bid["value"],pair=bid.get("combo"),buyable=affordable,after_reserve=saved,
                           positive=positive,replace=bid["replace"],recommended=bid["value"]>0))
    return detail


def earliest(states, books, anchor, opened, next_step, prediction):
    """Use quotes at or before the next interaction; do not use its consequences."""
    stamps=[s["frame"] for s in states]
    start=bisect_right(stamps,opened)-1
    must(start>=0 and stamps[start]==opened, "missing shelf snapshot")
    first=states[start]
    new=stock_items(first)
    must(len(new)==4 and len({s["token"]for s in new})==4, "uncertain shelf size")
    original={identity(q) for q in new}
    direct=any(q["frame"]==opened for q in books)
    latest=None
    result=dict(minimum=min(q["price"]for q in new),
                any_affordable=any(q["price"]<=first["gold"]for q in new),
                initial_cash=first["gold"], first_quote_at_arrival=direct)
    rejects=Counter()
    for doc in books:
        t=doc["frame"]
        if t<opened:
            continue
        if t>next_step or doc["room"]!=first["room"] or doc["map"]!=first["map"]:
            break
        end=bisect_right(stamps,t)-1
        near=states[end]
        if any(s["room"]!=first["room"] or s["map"]!=first["map"] or
               {identity(q)for q in stock_items(s)}!=original for s in states[start:end+1]):
            rejects["shelf_change"]+=1
            break
        if t-near["frame"]>60 or not same_bag(doc,near):
            rejects["no_aligned_snapshot"]+=1
            continue
        if (tuple(doc["slots"] or []) != tuple(anchor["slots"] or []) or
            doc["skull"]!=anchor["skull"] or (doc["backup"] or "")!=(anchor["nextSkull"] or "")
            or doc["gold"]!=first["gold"] or doc["bones"]!=anchor["bones"]):
            rejects["buyer_changed"]+=1
            break
        if prediction is not None and (doc["gold"]-doc["foodReserve"]!=prediction["cash"]):
            rejects["budget_changed"]+=1
            break
        rows=shortlist(doc,new,prediction)
        if rows is None:
            rejects["partial"]+=1
            continue
        gains=[q["positive"] for q in rows]
        hit=max(gains) if all(z is not None for z in gains) else None
        latest=dict(t=t,age=t-near["frame"],delay=t-opened,choice=doc["chosen"],cash=doc["gold"],
                    reserve=doc["foodReserve"],goods=rows,best=hit,
                    effective=hit>0 if hit is not None else None,
                    proposed=any(q["recommended"] for q in rows),after_reserve=any(q["after_reserve"] for q in rows))
        break
    return dict(result,checked=latest,reasons=dict(rejects))


def evaluate(states, decisions, record, history, orders, name):
    """One record per observed debit. Another purchase stops a first-shelf quote,
    but the interval for sales lasts until the next refresh or room transition."""
    by_frame={q["frame"]:q for q in states}
    pre={q["t"]:q for q in record["proposals"] if q["button"] and q["group"] in ("equipment","refresh")}
    acts={q["t"]:q for q in history["attempts"]}
    observed=[q for q in record["proposals"] if q["group"]=="refresh"]
    registered=[p for p in orders if p["signal"]=="refresh"]
    payments=[p for p in orders if p["signal"]=="equipment"]
    paid=set()
    cases=[]
    for order in registered:
        t=order["last"]
        row=pre[t]
        receipt=acts[t]
        item=dict(name=name,t=t,room=row["room"],chapter=row["chapter"],price=row["price"],
                  charged=order["debit"],attempts=order["requests"],wallet=row["cash"],reserved=row["food"],
                  slots=len([v for v in row["slots"] if v]),confirmed=False)
        cases.append(item)
        if order["debit"] is None:
            item["status"]="unresolved_debit"
            continue
        must(t in by_frame and row["usable"] and row["identity"] and receipt["room"]==row["room"]
             and receipt["id"]==row["id"] and order["cash"]==row["cash"],"refresh payment")
        initial=by_frame[t]
        f=forecast(row,initial["stage"])
        item.update(model=f)
        if not receipt["strict"] or not receipt["paired"]:
            item["status"]="no_verified_four"
            continue
        opened=t+receipt["all_four"]
        current=by_frame[opened]
        goods=stock_items(current)
        must(len(goods)==4 and current["gold"]==initial["gold"]-row["price"] and
             current["room"]==initial["room"] and current["map"]==initial["map"] and
             current["frame"]>=order["debit"],"wrong shelf")
        new={identity(x) for x in goods}
        valid=[x for x in goods if x["offer"].split("|")[1] not in receipt["pre_stock"]]
        classification={identity(v) for v in valid}
        following=next((b["frame"] for b in decisions if b["frame"]>t and b["chosen"].startswith("act ")),240000)
        must(following>=opened,"another action before the first shelf")
        proposal=earliest(states,decisions,initial,opened,following,f)
        ending=next((z["frame"] for z in states if z["frame"]>opened and
                     (z["room"]!=current["room"] or z["map"]!=current["map"])),240000)
        roll=next((b["frame"] for b in decisions if b["frame"]>t and b["chosen"]=="act refresh"),240000)
        stop=min(ending,roll)
        released=[q for q in pre.values() if opened<=q["t"]<stop and q["room"]==row["room"] and
                  (q["id"],q["price"],q["offer"]) in new]
        candidates=sorted(x["t"] for x in released)
        selected=sorted(x["t"] for x in released if (x["id"],x["price"],x["offer"]) in classification)
        purchased=[]
        same_name=[]
        for outcome in payments:
            step=outcome["last"]
            if step not in candidates or not outcome["proven"] or outcome["debit"] is None:
                continue
            must(acts[step]["paired"] and outcome["debit"]<stop and
                 step not in paid,"a duplicate or unavailable payment")
            paid.add(step)
            sale=dict(t=step,debit=outcome["debit"],replaced=outcome["index"],request=outcome["requests"],
                      name=acts[step]["article"],price=outcome["price"])
            (purchased if step in selected else same_name).append(sale)
        strict=sorted((q["t"],q["name"],q["price"]) for q in purchased)
        legacy=sorted((q["t"],q["item"],q["price"]) for q in receipt["new_purchase"])
        checked=proposal["checked"]
        item.update(confirmed=True,offered=len(valid),status="observed" if checked else "no_complete_quote",
                    revealed=opened,until=stop,censored=stop>=240000,exposure=proposal,requests=candidates,
                    fresh=selected,sales=purchased,prior_labels=legacy,same_name=same_name,aligned=legacy==strict)
        # A positive sale is observed even if the interval ends at the last step.
        # A negative is known only when the next episode boundary is observed.
        item["target"]=dict(affordable=proposal["any_affordable"],
                           utility=checked["effective"] if checked else None,
                           recommended=checked["proposed"] if checked else None,
                           offered=bool(candidates) if candidates or stop<240000 else None,
                           any_sale=bool(purchased or same_name) if purchased or same_name or stop<240000 else None,
                           new_sale=bool(purchased) if purchased or stop<240000 else None)
    not_tried={(p["room"],p["id"],p["price"],p["cash"]) for p in observed if not p["button"]}
    tried={(p["room"],p["id"],p["price"],p["cash"]) for p in observed if p["button"]}
    return dict(name=name,quotes=len(observed),unselected=sum(not p["button"] for p in observed),
                sessions_not_tried=len(not_tried-tried),requests=sum(bool(p["button"])for p in observed),
                lost=history["unmatched"],cases=cases)


def predict(rows, field):
    cohort=[q for q in rows if q["confirmed"] and q.get("model")]
    aligned=[q for q in cohort if q["target"][field] is not None]
    m=len(cohort)
    n=len(aligned)
    hit=sum(q["target"][field] for q in aligned)
    result=dict(coverage=n,measured=m,successes=hit,missing=m-n,
                rate_bounds=[hit/m,(hit+m-n)/m] if m else None)
    if n:
        pairs=[(q["model"]["probability"],int(q["target"][field])) for q in aligned]
        rate=hit/n
        mean=math.fsum(p for p,y in pairs)/n
        error=[abs(p-y) for p,y in pairs]
        # Bias is observed minus forecast. Bounds reflect only display rounding.
        result.update(rate=rate,mean=mean,expected_sum=mean*n,bias=rate-mean,absolute_bias=abs(rate-mean),
                      probability_limits=[math.fsum(max(0,p-.005) for p,_ in pairs)/n,
                                          math.fsum(min(1,p+.005) for p,_ in pairs)/n],
                      brier=math.fsum(e**2 for e in error)/n,
                      loss_limits=[math.fsum(max(0,e-.005)**2 for e in error)/n,
                                   math.fsum(min(1,e+.005)**2 for e in error)/n])
    return result


def inspect(rows):
    metrics={k:predict(rows,k) for k in ("affordable","utility","recommended","offered","any_sale","new_sale")}
    eligible=[q for q in rows if q["confirmed"]]
    with_quotes=[q for q in eligible if q["exposure"]["checked"]]
    sold=[s for q in eligible for s in q["sales"]]
    return dict(n=len(rows),categories=dict(Counter(v["status"]for v in rows)),verified=len(eligible),slots=4*len(eligible),
        spend=sum(v["price"]for v in rows if v["charged"] is not None),
        new_items=len(sold),bought_after=sum(bool(q["sales"])for q in eligible),
        keys=sum(len(q["fresh"])for q in eligible),equipment=sum(s["price"]for s in sold),
        replacing=sum(s["replaced"]>=0 for s in sold),conflicts=sum(not v["aligned"]for v in eligible),
        retained_offers=sum(len(q["same_name"])for q in eligible),truncated=sum(q["censored"] for q in eligible),
        direct=sum(q["exposure"]["checked"]["age"]==0 for q in with_quotes),
        contact=sum(q["exposure"]["first_quote_at_arrival"] for q in eligible),
        positions=dict(Counter(s["reason"] for q in with_quotes for s in q["exposure"]["checked"]["goods"])),
        targets=metrics)


def report(experiments):
    rows=[q for sample in experiments for q in sample["cases"]]
    chapters=sorted({q["chapter"] for q in rows})
    def group(data):
        return dict(total=inspect(data),
                    chapters={k:inspect([q for q in data if q["chapter"]==k]) for k in chapters})
    keys=[s["name"] for s in experiments]
    must(len(keys)==len(set(keys)), "duplicate process")
    return dict(inputs=len(experiments),totals=group(rows),
                counts={k:sum(s[k] for s in experiments) for k in ("quotes","unselected","requests","sessions_not_tried")},
                by_segment={key:group([q for q in rows if q["name"]==key]) for key in keys},
                drop_one={key:group([q for q in rows if q["name"]!=key]) for key in keys})
