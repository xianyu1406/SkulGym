"""Prospectively scored physical episodes. Original goal and alternative support remain distinct."""
import struct

from lift_decisions import verify_row, measure, num, flag
from shadow_contacts import load, digest


def interval(result,window=240):
    """Time to the original goal, with an explicit interval for censored observations."""
    start=result["source"]
    goal=result["goal"]
    limit=result["through"]
    if result["why_stop"]=="unknown_ground":
        limit-=1
    if not 0<=limit<=window or start==goal:
        raise ValueError("window")
    t=result["goal_at"]
    contacts=result["via"]
    if any(not 1<=r<=limit for r,_ in contacts) or any(a[0]>=b[0]for a,b in zip(contacts,contacts[1:])):
        raise ValueError("invalid contact trace")
    if t!=next((k for k,d in contacts if d==goal),None):
        raise ValueError("inconsistent end")
    bounds=[t,t] if t is not None else [min(window,limit+1),window]
    returned=next((k for k,d in contacts if d==start and (t is None or k<t)),None)
    left=result["depart"]
    if left is not None and (left<1 or left>limit):
        raise ValueError("departure")
    if contacts and (left is None or left>contacts[0][0]):
        raise ValueError("contact without departure")
    complete=limit==window
    if returned is not None:
        status="returned"
    elif t is not None:
        status="arrived_without_return"
    elif not complete:
        status="unknown"
    elif left is None:
        status="stayed"
    else:
        status="did_not_reach"
    return dict(bounds=bounds,returned=returned,disposition=status,confirmed_until=limit,
                no_exposure=False,goal_arrived=t is not None)


def inspect(folder,mode):
    """Price changes are prohibited unless they change the initial target."""
    if mode not in ("observe","apply") or (folder/"lift-mode.txt").read_text("utf-8-sig").strip()!=mode:
        raise ValueError("mode")
    tape=(folder/"actions.bin").read_bytes()
    if not tape or len(tape)%4:
        raise ValueError("tape")
    states={}
    last=-1
    for state in load(folder/"steering.tsv"):
        t=int(state["tick"])
        if not last<t<len(tape)//4 or int(state["mask"])!=struct.unpack_from("<I",tape,4*t)[0]:
            raise ValueError("control order")
        states[t]=state
        last=t
    offers=list(load(folder/"lift-bids.tsv"))
    expected=sorted(k for k,v in states.items()if v["planStage"]in ("1","2"))
    if expected!=[int(r["tick"])for r in offers]:
        raise ValueError("solve readback")
    different=[];exposed=[]
    for r in offers:
        i=int(r["tick"])
        changed=flag(r,"changed")
        verify_row(r,states[i],mode=="apply" and changed)
        if flag(r,"applied") and not changed:
            raise ValueError("early application")
        if flag(r,"exposed"):
            exposed.append(r)
        if changed:
            item=measure(states,r,240)
            item["window"]=interval(item)
            item["planned_action"]=[int(r[k]) for k in ("base","proposal","effective")]
            different.append(item)
    return dict(mode=mode,queries=len(offers),inspected=sum(flag(r,"inspected")for r in offers),
        exposed=len(exposed),accepted=sum(flag(r,"accepted")for r in offers),
        applied=sum(flag(r,"applied")for r in offers),changed=len(different),
        time_us=sum(num(r,"micros")for r in offers),work=sum(int(r["steps"])for r in offers),
        samples=exposed,decisions=different,first=different[0] if different else None,
        inputs={k:digest(folder/k)for k in ("actions.bin","steering.tsv","lift-bids.tsv","lift-mode.txt")},
        scope="Same exposed save. The first different choice is the analysis unit. Later events are descriptive.")


def pair_difference(left,right):
    """Return apply-minus-observe bounds, not an estimate for missing values."""
    if {left["mode"],right["mode"]}!={"observe","apply"}:
        raise ValueError("incomplete pair")
    v={x["mode"]:x["first"]["window"]["bounds"] for x in (left,right) if x["first"]is not None}
    if len(v)!=2:
        raise ValueError("an unexposed attempt is not a comparison")
    if not all(1<=bounds[0]<=bounds[1]<=240 for bounds in v.values()):
        raise ValueError("bounds")
    return [v["apply"][0]-v["observe"][1],v["apply"][1]-v["observe"][0]]
