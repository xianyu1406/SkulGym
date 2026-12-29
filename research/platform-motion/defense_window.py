"""Trace the gap between seeing an attack and having resources to respond."""
from collections import Counter
from cooldown_receipts import on,reason
from threat_stream import bits
from visible_motion import at_point,box_projection


def toward(z,q):
    u,v=z[6:8]
    if abs(u)+abs(v)<1e-6:return False
    return u*(q["x0"]-.5*(z[2]+z[4])) + v*(q["y0"]+.5*q["height"]-.5*(z[3]+z[5]))>0


def forecast(r):
    # Only the current world pose is needed. No held future or outcome label.
    box=run=moving=shared=False
    for t in range(1,7):
        if not shared and any(at_point(z,t,r)for z in r["risk"]):shared=True
        for c in r["box"]:
            if at_point(box_projection(c),t,r):
                box=True
                if c[-1]:run=True
                if toward(c,r):moving=True
    return dict(shared=shared,moving=moving,active=run,box=box,warning=bool(r["moving"]&2))


def previous(rows,available,names,end,limit=180):
    first=rows[end-1]["room"]
    chain=[]
    for j in range(end-1,max(-1,end-limit-1),-1):
        x=rows[j];access=available[j]
        if x["room"]!=first or x["t"]!=j or access["t"]!=j or x["sampled"]!=262143:break
        if j+1<end and rows[j+1]["held"]!=x["key"]:break
        can=bool(bits(x,"valid")and on(access,"ready")and not on(access,"evading")and not x["held"]&32)
        swap=bool(bits(x,"valid")and on(access,"swap")and not x["held"]&512)
        item=dict(lead=end-j,dash=can,swap=swap,reason=reason(access),wait=access["dash_cd"],swap_wait=access["swap_cd"],
                  key=x["key"],command=bool(x["key"]&32 and not x["held"]&32),
                  changed=bool(x["key"]&512 and not x["held"]&512),intent=access["after"]==j,
                  who=names.get(j),action=access["action"],evade=on(access,"evading"),immune=on(access,"invulnerable"),
                  mode=x["moving"],risk=x["policy"]if x["sequence"]else None,age=x["since_dash"],boxes=len(x["box"]),
                  reserved=bool(x["protection"]and x["cost"]>x["threshold"]),active_box=any(v[-1]for v in x["box"]))
        if item["lead"]<=22:
            item.update(forecast(x))
        chain.append(item)
    return chain


def summarize_at(event,series):
    eligible=[v for v in series if 3<=v["lead"]<=22]
    close=[v for v in series if v["lead"]<=6]
    arms={};counts=Counter(z["reason"]for z in eligible)
    def times(items):return [v["lead"]for v in items]
    for key in ("shared","moving","active","box","warning","active_box"):
        q=[r for r in eligible if r[key]]
        arms[key]=dict(n=len(q),earliest=max(times(q),default=None),latest=min(times(q),default=None),
                       dash=times([r for r in q if r["dash"]]),swap=times([r for r in q if r["swap"]]))
    prev=next((e for e in series if e["command"]),None)
    switch=next((e for e in series if e["changed"]),None)
    effective=False;begin=None
    if prev:
        # A prior key at the last possible decision boundary may be confirmed
        # after the injury. It is not credited with pre-injury protection.
        start=prev["lead"]
        possible=sorted((v for v in series if 1<=start-v["lead"]<=7),key=lambda a:-a["lead"])
        began=next((r for r in possible if r["evade"]),None)
        if began:effective=True;begin=began["lead"]
    return dict(t=event["t"],room=event["room"],amount=event["change"],hp=event["lost_hp"],shield=event["lost_shield"],
       known=event["attribution"]=="linked",box_owner=event["22"]["latest"]["boxes"]is not None,
       preceding=len(series),prev_dash=prev,evasion_before=effective,evasion_lag=(prev["lead"]-begin if begin is not None else None),
       final_evasion=min((x["lead"]for x in series if x["evade"]),default=None),
       prev_swap=switch,near_ready=times([r for r in close if r["dash"]]),near_swap=times([r for r in close if r["swap"]]),
       early_available=times([r for r in eligible if r["dash"]]),early_swap=times([r for r in eligible if r["swap"]]),
       counts=dict(counts),signals=arms)
