"""Open-loop and conditional checks. Enemy identity and attack ID survive resorting."""
from collections import Counter
import json,gzip,hashlib
from pathlib import Path
import numpy as np
import torch
from design import CFG,ROOT,OUT,write
from skulgym.duel.core import Engine

def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def source(label):
    m=read(OUT/label/"session.json")
    assert all(m[x] for x in ("save_unchanged","matched","isolated","removed","game_exited"))
    assert m["plan_sha"]==digest(CFG/(label+".json"))
    for t in m["trials"]:
        p=OUT/label/t["file"]
        assert digest(p)==t["sha256"]
        with gzip.open(p,"rt",encoding="utf8") as f:
            rows=[json.loads(x) for x in f]
        yield t,rows[0]["case"],[r["s"] for r in rows]

def score(real,pred,tol=2):
    rest=list(pred);errors=[];miss=[]
    for j,k in real:
        ix=[(abs(j-a),i) for i,(a,t) in enumerate(rest) if t==k and abs(j-a)<=tol]
        if ix:
            dt,i=min(ix);rest.pop(i);errors.append(dt)
        else:miss.append((j,k))
    return dict(tp=len(errors),fn=len(miss),fp=len(rest),n=len(real),dt=errors,miss=miss,extra=rest)

def extract(d):
    ids=d[0]["enemyIds"][:2];pid=d[0]["playerId"]
    assert d[0]["enemyNames"][:2]==["Ent","Ent"]
    data={k:[] for k in ("wind","cast","touch","hurt","evade","hit","death","interrupted","self_cast")}
    loc={k:[] for k in ("cast","touch","hurt","evade")}
    history={};guard=[];dash=None;mode=""
    for i,s in enumerate(d):
        for e in s["events"]:
            src=e["src"];dst=e["dst"];name=e["kind"]
            if src==pid:
                if name=="start" and e["tag"]=="Dash":
                    mode="chain" if dash is not None and i-dash<=24 else "single";dash=i
                if name=="start" and e["tag"] in ("Jump","BasicAttack") and dash is not None and i-dash<24:
                    mode=e["tag"]
                if name=="cast":data["self_cast"].append((i,0))
                if name=="health" and dst in ids and e["amount"]>0:
                    data["hit"].append((i,ids.index(dst)))
            if src not in ids:continue
            k=ids.index(src)
            if name=="death":data["death"].append((i,k))
            if name=="start" and e["clip"]=="Attack":
                history[k]=(i,e["move"]);data["wind"].append((i,k));loc["cast"].append((i+45,k))
            if name=="start" and e["clip"].startswith("Hit") and k in history:
                j,serial=history[k]
                if i-j<=45:
                    data["interrupted"].append((i,k))
                    if (j+45,k) in loc["cast"]:loc["cast"].remove((j+45,k))
                history.pop(k,None)
            if name=="cast":
                data["cast"].append((i,k))
                if e["hasBox"]:
                    l,b,r,h=e["box"]
                    x,y=d[max(i-1,0)]["footX"],d[max(i-1,0)]["footY"]
                    if x+s["halfWidth"]+.020>=l and x-s["halfWidth"]-.020<=r and y<=h+.020 and y+s["bodyHeight"]+.020>=b:
                        loc["touch"].append((i,k))
                        loc["evade" if s["evasion"] else "hurt"].append((i,k))
            if name=="health" and dst==pid:
                data["touch"].append((i,k))
                if e["amount"]>0:data["hurt"].append((i,k))
                elif e.get("evading",s["evasion"]):data["evade"].append((i,k))
                if dash is not None and i-dash<24:
                    guard.append(dict(tick=i,age=i-dash+1,context=mode,evaded=e.get("evading",s["evasion"]),damage=e["amount"]))
    loc["cast"]=[(i,k) for i,k in loc["cast"] if i<len(d)]
    return data,loc,guard

def sim_events(y):
    d={k:[] for k in ("wind","cast","touch","hurt","evade","hit","death","interrupted","self_cast")}
    for i,t in enumerate(y.tolist(),1):
        if t[7]:d["self_cast"].append((i,0))
        for k in (0,1):
            a=t[11+11*k:22+11*k]
            for name,v in (("wind",a[2]==1),("cast",a[5]),("touch",a[6]),("hurt",a[8]),("evade",a[7]),("hit",a[4]),("death",a[4] and not a[1]),("interrupted",a[9])):
                if v:d[name].append((i,k))
    return d

def simulate(cases,device,backend="warp",override=None):
    e=Engine(len(cases),device,backend,1,override=override)
    n=max(len(c["keys"]) for c in cases)
    seq=torch.tensor([c["keys"]+[0]*(n-len(c["keys"])) for c in cases],device=device).T
    return torch.cat([e.tick(a).clone() for a in seq],1).cpu().numpy()

def calib(label,out=OUT,device="cpu",override=None):
    trials=list(source(label));cases=[x[1] for x in trials]
    logs=simulate(cases,device,override=override)
    if device=="cuda":assert np.array_equal(logs,simulate(cases,"cpu","rust",override))
    result=[]
    for k,(meta,case,d) in enumerate(trials):
        real,local,guards=extract(d)
        model=sim_events(logs[k,:len(d)-1])
        result.append(dict(name=case["name"],file=meta["file"],live=real,sim=model,guard=guards,
                 local={n:score(real[n],v) for n,v in local.items()},independent={n:score(v,model[n]) for n,v in real.items()},
                 live_cast=bool(real["cast"]),sim_cast=bool(model["cast"]),source=meta["sha256"]))
    summary=dict(n=len(result),live_cast=sum(r["live_cast"] for r in result),sim_cast=sum(r["sim_cast"] for r in result))
    for mode in ("local","independent"):
        summary[mode]={}
        for k in result[0][mode]:
            z=[r[mode][k] for r in result]
            errors=sum((v["dt"] for v in z),[])
            summary[mode][k]=dict(**{q:sum(v[q] for v in z) for q in ("tp","fn","fp","n")},
                median=float(np.median(errors)) if errors else None,p95=float(np.percentile(errors,95)) if errors else None)
    write(out/(label+"-audit.json"),dict(summary=summary,cases=result))
    print(label,summary["n"],summary["live_cast"],summary["sim_cast"])
    for mode in ("local","independent"):print(mode,{k:[v["tp"],v["fn"],v["fp"]] for k,v in summary[mode].items()})
    return result

if __name__=="__main__":
    calib("probe",device="cuda")
    calib("controls",device="cuda")
