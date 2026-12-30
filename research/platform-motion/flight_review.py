"""Make a non-executable movement review record. Observed futures remain separate from proposals."""
import json
import math

from threat_stream import require


def projected(plan):
    if not plan:return None
    require(1<=plan["age"]==len(plan["path"])<=120 and plan["deck"]>=0 and
        plan["path"][0][0]==plan["key"] and all(math.isfinite(p)for row in plan["path"]for p in row),"plan")
    for i,name in ((16,"jump"),(32,"dash")):
        step=plan[name]
        require([j for j,(a,x,y)in enumerate(plan["path"])if a&i]==([step]if step>=0 else []),"confirmed schedule")
    return dict(s=plan["deck"],p=plan["score"],j=plan["jump"],d=plan["dash"],v=plan["path"])


def track(method,stamp,commands,limit):
    decision=[]
    for age,step in enumerate(method["log"]):
        require(step["when"]==stamp+age and step["actual"]==commands[age],"real decision alignment")
        q=projected(step["chosen"])
        if q is None or q["v"][0][0]!=commands[age]:
            require(age==len(method["log"])-1,"factual continuation after changed action")
        renewed=step["suffix"]
        require((not step["kept"]or step["chosen"]==renewed)and
                (not renewed or not step["reasons"]),"retention")
        decision.append(dict(plan=q,keep=bool(step["kept"]),test=bool(step["tried"]),why=step["reasons"],
            candidate=step["offered"],old=renewed["score"]if renewed else None,work=step["cost"],
            track=step.get("tracked"),x=step["target"],aim=step["aim"],dev=step["deviation"]))
    stop=method["stop"];n=method["common"]
    require(len(decision)<=limit and len(decision)==n+int(stop in ("different","no_plan")),"branch length")
    return dict(n=n,stop=stop,v=decision)


def event(before,after,spec,observed,limit,platforms):
    t=spec["t"];source=spec["source"];goal=spec["goal"]
    require(t==before["t"]==after["t"]==observed["t"] and before["tag"]==after["tag"] and
        0<=source<len(platforms) and 0<=goal<len(platforms),"opening")
    require(len(observed["buttons"])==len(observed["x"])==len(observed["y"])==observed["length"] and
            1<=limit<=observed["length"],"ground truth")
    moves=observed["buttons"]
    choices={};variants=("feedback","reuse","tape","protected","free")
    for key in variants:
        options=[track(obj["methods"][key],t,moves,limit)for obj in (before,after)]
        require(options[0]["v"][0]["plan"]==options[1]["v"][0]["plan"],"equal start")
        if key in ("protected","free"):
            require(options[0]==options[1],"no difference expected")
        choices[key]=options
    path=[[spec["x"],spec["y"]],*map(list,zip(observed["x"],observed["y"],strict=True))]
    return dict(run=before["tag"],t=t,head=observed["head"],start=source,edge=spec["target"],
       goal=goal,landing=observed["landing"],label=observed["result"],work=limit,hp=observed["hurt"],
       hit=observed["hit"],ground=platforms,moves=moves,actual=path,choices=choices)


def embed(template,events):
    require(template.count("__SCENES__")==1 and len(events)>0,"template")
    # Only data, never markup from game state.
    content=json.dumps(events,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    for s,t in [("<","\\u003c"),(">","\\u003e"),("&","\\u0026"),("\u2028","\\u2028"),("\u2029","\\u2029")]:
        content=content.replace(s,t)
    return template.replace("__SCENES__",content)
