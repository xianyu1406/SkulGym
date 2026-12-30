"""Released control, ordinary physical event, destination and target region are separate outcomes."""
from collections import Counter
from jump_witness import flag,require,LAUNCH
from receipt_replay import review,ready,known,owner


def meaningful(current,nav):
    if not nav or not int(nav["requested"])or int(nav["to"])<0:return None
    return (int(nav["to"]),owner(current))


def milestones(frames,commands,start,source,target,goal,gx,limit=300):
    initial=frames[start]
    require(flag(initial,"ground")and initial["floor"]==source and target!=source and
            known(initial)and 1<=limit<=300,"anchor")
    base=meaningful(initial,commands.get(start))
    require(base is not None and base[0]==goal,"objective")
    events={}
    def note(name,at):
        if name not in events:events[name]=dict_landing(at)
    walk=0.;harm=0.;excess=0.
    def dict_landing(at):
        return dict(at=at-start,x=frames[at]["x"],y=frames[at]["y"],walk=walk,harm=harm,
                    ground=flag(frames[at],"ground"),deck=frames[at]["floor"])
    trace=Counter()
    stop="limit";end=start;started=False
    for tick in range(start,min(len(frames),start+limit+1)):
        x=frames[tick]
        if tick>start:
            p=frames[tick-1]
            if any(initial[k]!=x[k]for k in ("room","version","player","form","epoch")):
                stop="changed";break
            if not known(x):stop="unavailable";break
            if p["key"]!=x["held"]:stop="readback";break
            walk+=abs(x["x"]-p["x"])
            excess=max(excess,abs(gx-x["x"])-abs(gx-initial["x"]))
            harm+=max(0.,x["taken"]-p["taken"])
            for k in LAUNCH:
                require(x[k]>=p[k],"actions went backwards")
                if x[k]>p[k]:
                    trace[k]+=x[k]-p[k];note("first_"+k,tick)
        end=tick
        if x["key"]&16 and not x["held"]&16:note("new_press",tick)
        if x["key"]&3:note("horizontal",tick)
        req=meaningful(x,commands.get(tick))
        if req is None:
            note("unobserved_request",tick)
        elif req[0]!=base[0]or base[1]and req[1]and req[1]!=base[1]:
            note("new_request",tick)
        if not flag(x,"ground"):
            started=True;note("airborne",tick)
        if x["floor"]!=source or not flag(x,"ground"):note("off_source",tick)
        if flag(x,"ground")and x["floor"]>=0:
            if started:note("contact",tick)
            if x["floor"]==target:note("first_target",tick)
            if x["floor"]==goal:
                note("final_support",tick)
                if abs(gx-x["x"])<=initial["width"]:note("near",tick)
    if end==len(frames)-1 and end-start<limit:stop="record_end"
    prior=events.get("new_request",{}).get("at",end-start+1)
    retained={k:v["at"]for k,v in events.items()if v["at"]<prior}
    return dict(n=end-start,stop=stop,seen=events,prior=retained,steps=dict(trace),walk=walk,
                extra=excess,harm=harm,range=initial["width"],last=dict_landing(end))


def actual(frames,commands,solves,observation):
    t=int(observation["tick"]);a=int(observation["origin"])
    source=int(observation["source"]);target=int(observation["target"])
    goal=int(observation["goal"]);op=int(observation["op"])
    e=frames[t]
    require(review(frames,commands,solves,a)==(t,"offer") and ready(e,op)and
        e["key"]==int(observation["current"]) and e["held"]==int(observation["held"]),"first real release")
    visits=milestones(frames,commands,t,source,target,goal,float(observation["goalX"]))
    return dict(start=a,eligible=t,op=op,attempt=frames[a]["key"],now=e["key"],move=op,source=source,
       destination=target,overall=goal,location=float(observation["goalX"]),initial_clock=t-a,
       suggested=int(observation["new_first"]),simulation_touches=int(observation["new_land"]),
       prior_predicted=int(observation["old_land"]),basis=observation["why"],seen=visits)
