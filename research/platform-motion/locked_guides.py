"""Observe grounded launch requests, movement restrictions and the first opportunity to replan.

Only the data known on or before a candidate tick enter candidate(). Later
arrivals and natural commands measure the baseline. None of those measurements
is evidence of the effect of issuing a different control.
"""
from collections import Counter, defaultdict
import math
from air_handover import read_table
from jump_witness import rise, difference, flag, separation, link_event, require
from joint_evidence import distribution
from post_input import stage_inputs
from observation_packets import MOVEMENT


def match_kind(r):
    if not rise(r):
        return "none"
    if not flag(r, "ground"):
        return "air_jump"
    return "drop" if r["key"] & 8 else "ground_jump"


def candidate(now, observed, edge, elapsed, history):
    # Nothing outside the current episode's visible prefix.
    if not (1 <= elapsed <= 24) or history["new_event"] or history["issued"] or history["away"] or history["switched"]:
        return None
    if not (flag(now, "seen") and flag(now, "valid") and flag(now, "ground") and now["body_live"] and
            not now["locked"] and not now["guard"] and now["active"] > 0 and not flag(now, "transformed")):
        return None
    if flag(now, "block") or flag(now, "bound") or now["held"] & 16 or now["key"] & ~11 or now["floor"] != edge["source"]:
        return None
    if edge["kind"] == "drop" and not now["deck"] & 1:
        return None
    if not observed or not int(observed["requested"]) or int(observed["to"]) != edge["goal"] or edge["goal"] < 0:
        return None
    if int(observed["source"]) != edge["source"] or int(observed["target"]) != edge["target"]:
        return None
    if int(observed["movement"]) != edge["op"] or edge["target"] < 0:
        return None
    return dict(delay=elapsed, key=now["key"], current_phase=now["phase"], motion=now["stage"],
                guided=bool(int(observed["guided"])), age=int(observed["age"]), quiet=not history["other"])


def follow(frames, steering, requests, edge):
    t = edge["tick"]
    origin = frames[t]
    switches = dict(new_event=False, issued=False, away=False, switched=False, other=False)
    times = {}
    def mark(k, yes, j):
        if yes and k not in times:
            times[k] = j
    stop, span = "window", 0
    plan = None
    commands = []
    avail = None
    watch = 0
    x0 = origin["x"]
    damage = 0.
    previous_sign = (origin["key"] & 3)
    for age in range(1,121):
        if t + age == len(frames):
            stop = "end"
            break
        r = frames[t+age]
        prev = frames[t+age-1]
        cut = separation(origin,r)
        if cut or r["version"] != origin["version"] or r["held"] != prev["key"]:
            stop = cut or ("graph" if r["version"] != origin["version"] else "readback")
            break
        if r["locked"]:
            stop = "noninteractive"
            break
        span = age
        current = steering.get(t+age)
        contact = flag(r,"ground") and r["floor"] >= 0
        observed = bool(current and int(current["requested"]) and int(current["to"]) >= 0)
        mark("unblocked",not flag(r,"block"),age)
        mark("released", not r["held"] & 16,age)
        mark("off",not flag(r,"ground") or contact and r["floor"] != edge["source"],age)
        mark("unknown_floor",flag(r,"ground") and r["floor"] < 0,age)
        mark("arrived", contact and r["floor"] == edge["target"],age)
        mark("destination",contact and r["floor"] == edge["goal"],age)
        mark("return","off" in times and contact and r["floor"] == edge["source"],age)
        mark("replan",t+age in requests,age)
        mark("new_goal",observed and edge["goal"] >= 0 and int(current["to"]) != edge["goal"],age)
        mark("changed_first",observed and int(current["target"]) >= 0 and int(current["target"]) != edge["target"],age)
        mark("edge_lost",observed and int(current["target"]) < 0,age)
        mark("no_goal",not observed,age)
        mark("other_actor",r["fight"] and r["actor"] and edge["actor"] and r["actor"] != edge["actor"],age)
        mark("ceiling",r["roof"] and not prev["roof"],age)
        mark("pressed",rise(r),age)
        mark("replacement",rise(r) and edge["kind"]==match_kind(r),age)
        mark("button",bool(r["key"] & ~11),age)
        mark("other",bool(r["key"] & ~27),age)
        mark("shift",abs(r["x"]-x0)>.4,age)
        damage += max(0,r["taken"]-prev["taken"])
        mark("hurt",r["taken"]>prev["taken"],age)
        sign = r["key"] & 3
        mark("reverse",sign in (1,2) and previous_sign in (1,2) and sign != previous_sign,age)
        if sign in (1,2):
            previous_sign=sign
        dh = difference(r,prev)
        mark("event",bool(dh),age)
        mark("desired",dh.get(edge["kind"],0)>0,age)
        if dh and len(commands)<5:
            commands.append(dict(age=age,events=dh))
        switches.update(new_event="event" in times,issued="pressed" in times,
                        away="off" in times or "unknown_floor" in times,other="other" in times,
                        switched=any(k in times for k in ("new_goal","changed_first","other_actor")))
        if observed:
            watch += 1
        if avail is None and not switches["away"] and not flag(r,"block") and not r["held"] & 16:
            avail=age
        if plan is None:
            plan=candidate(r,current,edge,age,switches)
    if plan is not None:
        j=plan["delay"]
        plan["next_attempt"]=times["pressed"]-j if "pressed" in times else None
        plan["until_event"]=times["event"]-j if "event" in times else None
        plan["remaining"]=span-j
        plan["continued"]=not any(times.get(k,121)<=j for k in ("no_goal","edge_lost","replan"))
        plan["natural_by_six"]=plan["next_attempt"] is not None and 0<plan["next_attempt"]<=6
    return dict(end=stop,span=span,times=times,usable=avail,sightings=watch,events=commands,
                candidate=plan,taken=damage)


def inspect(frames, reads, commands, requests):
    seen = set()
    cases = []
    for c in commands:
        rec = {k:int(v) for k,v in c.items()}
        t = rec["tick"]
        require(0<=t<len(frames) and t not in seen and t in reads, "entry order")
        seen.add(t)
        r = frames[t]
        s = reads[t]
        require(r["key"]==int(s["mask"]) and r["held"]==int(s["held"]) and rec["after"]==int(s["proposedMask"]) and
                r["room"]==rec["room"]==int(s["room"]) and r["version"]==rec["version"]==int(s["version"]), "guide identity")
        fired = rise(r)
        kind = match_kind(r)
        old_down = rec["op"] == 2 and rec["age"] == 0
        edge = dict(tick=t,room=r["room"],version=r["version"],source=rec["source"],target=rec["target"],
                    op=rec["op"],age=rec["age"],goal=int(s["to"]),motion=r["stage"],phase=r["phase"],form=r["form"],
                    actor=r["actor"] if r["fight"] else 0,nav=r["nav"],fight=r["fight"],guard=r["guard"],
                    lock=flag(r,"block"),menu=r["locked"],bound=flag(r,"bound"),enabled=r["active"],ground=flag(r,"ground"),
                    thin=bool(r["deck"]&1),support=r["floor"],state=flag(r,"valid"),held=r["held"],mask=r["key"],
                    versioned=t in requests,wall=r["wall"],ceiling=r["roof"],kind=kind,jump=fired,
                    after=rec["after"],matched=rec["after"]==(r["key"]&MOVEMENT),raw=rec.get("raw"),
                    first=rec["age"]==0,drop_intent=old_down,expected=False,instant=False)
        if fired:
            event,lag,power=link_event(frames,t)
            edge.update(event=event,lag=lag,expected=event==kind,instant=event==kind and lag==1,power=power)
            if flag(r,"ground"):
                edge["follow"]=follow(frames,reads,requests,edge)
        if fired or edge["first"] or rec["after"]&16 or rec.get("raw",0)&16:
            cases.append(edge)
    return dict(guides=len(seen),cases=cases)


def collect(play):
    frames=stage_inputs(play)
    steering={int(r["tick"]):r for r in read_table(play/"steering.tsv")}
    requests={int(v["tick"]) for v in read_table(play/"lift-bids.tsv")}
    over=[r for r in steering.values() if int(r["guided"]) and int(r["proposedMask"])>=0 and int(r["age"])>=0]
    def earlier(row):
        item={k:row[k] for k in ("tick","room","version","source","target","age")}
        return dict(item,op=row["movement"],after=row["proposedMask"])
    sampled=inspect(frames, steering, map(earlier,over), requests)
    primary=None
    if (play/"guide-commands.tsv").exists():
        primary=inspect(frames,steering,read_table(play/"guide-commands.tsv"),requests)
    return dict(sparse=sampled,complete=primary,n=len(frames))


def statistics(cases):
    groups=defaultdict(Counter)
    lags=defaultdict(list)
    failures=[]
    for r in cases:
        if r["first"]:
            groups["all"]["starts"]+=1
            groups["all"]["direct"]+=int(r["versioned"])
        if not r["jump"]:
            groups["all"]["no_press"]+=1
            continue
        for label in ("all",r["kind"],r["kind"]+("/locked" if r["lock"] else "/free")):
            u=groups[label]
            u["n"]+=1
            u["native_"+r["event"]]+=1
            for field in ("instant","expected","matched","fight","first","lock","bound","thin","ground","state"):
                u[field]+=int(r[field])
            if r["ground"]:
                v=r["follow"];times=v["times"]
                for field in ("arrived","destination","ceiling","hurt","return","new_goal","other_actor","replan"):
                    u[field]+=int(field in times)
                if r["event"] in ("none","replaced"):
                    u["failure"]+=1
                    for end in (24,48,120):
                        for field in ("pressed","desired","arrived","unblocked","off","new_goal","changed_first","other_actor","hurt"):
                            u[field+str(end)]+=int(times.get(field,121)<=end)
                    q=v["candidate"]
                    if q is not None:
                        u["candidate"]+=1
                        u["strict"]+=int(q["continued"] and q["quiet"])
                        u["stays_guided"]+=int(q["guided"])
                        u["retried_six"]+=int(q["natural_by_six"])
                        lags[label+"/first"].append(q["delay"])
                        if q["next_attempt"] is not None:
                            lags[label+"/retry"].append(q["next_attempt"])
        if r["ground"] and r["event"] in ("none","replaced"):
            failures.append(dict(tag=r.get("tag",""),tick=r["tick"],kind=r["kind"],state=r["motion"],age=r["age"],
                blocked=r["lock"],follow=r["follow"]))
    return dict(counts={k:dict(v) for k,v in groups.items()},
                delay={key:distribution(items) for key,items in lags.items()},failures=failures)
