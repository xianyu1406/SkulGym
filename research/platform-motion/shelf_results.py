"""Post-check only. No action in this module can recommend a specific shop purchase."""
from collections import Counter
from bisect import bisect_right
from retail_observation import snapshots,book,must


def paid(s):
    return [a["offer"].split("|")[1]for a in s["seen"]if a["family"]=="equipment"and
        a["unit"]=="Gold"and a["available"]and a["price"]>0 and a["offer"].startswith("Item|")]


def added(x,y):
    return sorted((Counter(y)-Counter(x)).elements())


def weapon(s):
    return sorted(x for x in (s.get("skull"),s.get("nextSkull"))if x)


def change(prior,after,name):
    old=weapon(prior)
    new=weapon(after)
    arriving=added(old,new);lost=added(new,old)
    return name in lost and bool(arriving)and len(old)==len(new)


def consider_gear(row,before,after):
    article=row["offer"].split("|")[1]
    selected=row["replacing"]
    a=before.get("slots")or[]
    b=after.get("slots")or[]
    if len(a)!=len(b)or not 0<=selected<len(a):return dict(slot_valid=False)
    original=a[selected]
    x=before.get("items")or[];y=after.get("items")or[]
    incoming=y.count(article)>x.count(article)
    old=bool(original and x.count(original)>y.count(original))
    return dict(slot_valid=True,prior=original,after=b[selected],wanted=article,filled=bool(original),
          empty_before=sum(not z for z in a),item_added=incoming,old_removed=old,position=b[selected]==article,
          replaced=bool(original and old and incoming),exact=bool(original and old and incoming and b[selected]==article))


def checkout(row,at,states,stop):
    pre=states[at]
    must(row["t"]==pre["frame"]and row["room"]==pre["room"],"opening")
    pair={"t":row["t"],"room":row["room"],"id":row["id"],"price":row["price"],"action":row["action"],
           "group":row["group"],"chapter":pre["chapter"],"pre_items":len(pre["shelf"]),"pre_stock":paid(pre),
           "wallet":pre["gold"],"reserved":row["food"],"inferred":row["unit"]=="Gold_inferred",
           "until":stop,"paired":False,"strict":False,"wait":None,"seen":False}
    for post in states[at+1:]:
        if post["frame"]>=stop or post["room"]!=pre["room"]or post["map"]!=pre["map"]:break
        if pre["gold"]-post["gold"]!=row["price"]:continue
        if not pair["seen"]:
            pair.update(seen=True,first_money=post["frame"]-pre["frame"])
        if row["group"]=="refresh":
            new=paid(post)
            gain=added(pair["pre_stock"],new)
            if not pair["pre_stock"]or not gain:continue
            if not pair["paired"]:
                pair.update(paired=True,wait=post["frame"]-pre["frame"],fresh=gain,
                            initial_now=new,stock_changed=post["frame"])
            if len(new)==4 and not pair["strict"]:
                pair.update(strict=True,all_four=post["frame"]-pre["frame"],four_new=gain)
        elif row["group"]=="equipment":
            article=row["offer"].split("|")[1]
            if article not in added(pre["items"]or[],post["items"]or[]):continue
            pair.update(paired=True,wait=post["frame"]-pre["frame"],slot_check=consider_gear(row,pre,post),
                        article=article,intended=row["replacing"])
            break
    return pair


def awakening(rows,states,stamps,actions):
    merged=[];jobs=[];prior=None
    for r in sorted(rows,key=lambda q:q["t"]):
        if not r["button"]or r["group"]!="awakening":continue
        t=r["t"];j=bisect_right(stamps,t)-1
        if not r["identity"]or not r["usable"]or j<0 or stamps[j]!=t:
            jobs.append(dict(t=t,available=False,action=r["action"],room=r["room"]))
            prior=None
            continue
        s=states[j];skeleton=r["action"][7:]
        starts=dict(t=t,available=True,action=r["action"],room=r["room"],prior=weapon(s),cost=r["price"],bones=s["bones"],name=skeleton)
        compound=prior and prior["available"] and all(starts[k]==prior[k]for k in ("action","room","prior","cost","bones")) and t-prior["t"]<=1200
        if compound:
            consistent=not any(prior["t"]<v["frame"]<t and v["chosen"]!="act "+r["action"]for v in actions)
            unchanged=all(v["bones"]==prior["bones"] and weapon(v)==prior["prior"] and v["room"]==prior["room"]
                      for v in states[bisect_right(stamps,prior["t"]):j])
            if consistent and unchanged:
                prior["attempts"].append(t);merged.append(t);continue
        prior=dict(starts,attempts=[t]);jobs.append(prior)
    for task in jobs:
        if not task["available"]:continue
        start=task["t"]
        idx=bisect_right(stamps,start)-1
        intro=states[idx];later=task["attempts"][1:]
        unpaired=[v for v in actions if v["frame"]>start and v["frame"]not in later]
        end=min(start+1201,unpaired[0]["frame"]if unpaired else start+1201)
        task.update(until=end,deduct=None,new_form=None,paired=None,swap_only=False,
                    consistent=task["name"]in task["prior"],bill=task["cost"]>0)
        for w in states[idx+1:]:
            if w["frame"]>=end or w["room"]!=intro["room"]or w["map"]!=intro["map"]:break
            when=w["frame"]-start
            valid=task["cost"]>0 and intro["bones"]-w["bones"]==task["cost"]
            switched=change(intro,w,task["name"])
            if weapon(intro)==weapon(w) and intro["skull"]!=w["skull"]:task["swap_only"]=True
            if valid and task["deduct"]is None:task["deduct"]=when
            if switched and task["new_form"]is None:
                task.update(new_form=when,formed=weapon(w))
            if valid and switched and task["paired"]is None:task["paired"]=when
    return dict(jobs=jobs,merged=merged)


def follow(folder,ledger):
    states,_=snapshots(folder)
    stamp=[s["frame"]for s in states]
    actions=[v for v in book(folder)if v["chosen"].startswith("act ")]
    signals=sorted(set(v["frame"]for v in actions))
    attempts=[];missing=[]
    rows=ledger["proposals"]
    for r in rows:
        if not r["button"]or r["group"]not in ("equipment","refresh"):continue
        t=r["t"];j=bisect_right(stamp,t)-1
        if not (r["usable"]and r["identity"]and j>=0 and stamp[j]==t):
            missing.append({k:r[k]for k in ("t","room","action","price","group","replacing")});continue
        k=bisect_right(signals,t)
        limit=min(t+241,signals[k]if k<len(signals)else t+241)
        attempts.append(checkout(r,j,states,limit))
    for roll in attempts:
        if roll["group"]!="refresh":continue
        roll["new_purchase"]=[]
        for purchase in attempts:
            if purchase["t"]<=roll["t"] or purchase["room"]!=roll["room"]:continue
            if purchase["group"]=="refresh":break
            if any(k["room"]==roll["room"]and roll["t"]<k["frame"]<=purchase["t"] and
                   k["chosen"]=="act refresh" for k in actions):break
            if purchase["paired"] and roll["paired"] and purchase["t"]>=roll["stock_changed"]:
                # Conservative attribution: ignore items already offered on the old shelf.
                if purchase["article"]not in roll["pre_stock"]and purchase["article"]in roll.get("four_new",roll["fresh"]):
                    roll["new_purchase"].append(dict(t=purchase["t"],item=purchase["article"],price=purchase["price"]))
    return dict(attempts=attempts,unmatched=missing,awakening=awakening(rows,states,stamp,actions))


def overview(groups):
    roll=[];equipment=[];unlinked=Counter();tested=[];skipped=0
    for v in groups.values():
        for item in v["attempts"]:
            if item["group"]=="refresh":roll.append(item)
            if item["group"]=="equipment":equipment.append(item)
        unlinked.update(x["group"]for x in v["unmatched"])
        skipped+=len(v["awakening"]["merged"])
        tested.extend(v["awakening"]["jobs"])
    def tally(rows):
        return dict(n=len(rows),price=[r["price"]for r in rows],cash=sum(r["seen"]for r in rows),
                   inferred=sum(r["inferred"]for r in rows),
                   different=sum(r["paired"]for r in rows),after_four=sum(r["strict"]for r in rows),
                   paid_followup=sum(bool(r["new_purchase"])for r in rows),total_paid=sum(p["price"]for r in rows for p in r["new_purchase"]),
                   cost=sum(r["price"]for r in rows if r["seen"]),
                   shelf_before=dict(Counter(str(len(r["pre_stock"]))for r in rows)),
                   unconfirmed=[(len(r["pre_stock"]),r["price"],r["chapter"])for r in rows if not r["paired"]])
    slots=[r["slot_check"]for r in equipment if r["paired"]and r["intended"]>=0]
    measured=[r for r in tested if r["available"]]
    stamps=[r["paired"]for r in measured if r["paired"]is not None]
    return dict(count=len(groups),unmatched=dict(unlinked),prices=tally(roll),
           distribution={str(ch):tally([r for r in roll if r["chapter"]==ch])for ch in sorted({s["chapter"]for s in roll})},
           equip=dict(n=len(equipment),paid=sum(r["seen"]for r in equipment),bought=sum(r["paired"]for r in equipment),
              position=len(slots),defined=sum(y["slot_valid"]for y in slots),
              filled=sum(v.get("filled",False)for v in slots),replaced=sum(v.get("replaced",False)for v in slots),
              exact=sum(v.get("exact",False)for v in slots)),
           awakening=dict(requests=len(tested)+skipped,groups=len(tested),retries=skipped,seen=len(measured),
             billed=sum(r["deduct"]is not None for r in measured),
             transformed=sum(r["new_form"]is not None for r in measured),swap_observed=sum(r["swap_only"]for r in measured),
             paid_change=stamps,immediate=sum(t<=240 for t in stamps)))
