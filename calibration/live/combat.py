"""V3 read-only measurement client. One guarded private game session."""
import sys
import argparse
from pathlib import Path
import gzip,json,math,time
from dataclasses import asdict
import numpy as np
from capture import ASSEMBLY,HERE,ROOT,Session,SkulEnv,RunConfig,running,check_build,profile_hashes,skulgym,digest,write
from skulgym.spaces import button_mask
sys.path.append(str(HERE.parent/"v3"))
from keys import wire,buttons

def clean(x):
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,list):return [clean(v) for v in x]
    if isinstance(x,float) and not math.isfinite(x):return None
    return x

def run(plan,out,seed):
    cases=json.loads(plan.read_bytes())
    out.mkdir(parents=True,exist_ok=False)
    sess=Session(logs=ROOT.parents[1]/"work"/"v3logs")
    if running() or sess.bridge.exists():raise RuntimeError("Existing player/plugin left alone")
    before=profile_hashes()
    db=dict(schema="skulgym.trace/3",plan_sha=digest(plan),start=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        module=skulgym.__file__,python=sys.executable,bridge=digest(HERE/"bin/SkulGym.dll"),
        assembly=ASSEMBLY,build=check_build(sess),saves=len(before),trials=[])
    save=lambda:write(out/"session.json",db)
    save()
    try:
        sess.start()
        db.update(version=sess.status["version"],isolated=sess.status["isolated"])
        if db["version"]!="v1.09.02.3a3" or not db["isolated"]:raise RuntimeError("live guard")
        for index,case in enumerate(cases):
            cfg=RunConfig(start=case.get("scene","entry"),frame_skip=1,chapter=1,traits="none",difficulty="normal")
            env=SkulEnv(cfg,session=sess)
            path=out/f"{index:03d}-{case['name']}.jsonl.gz"
            trial=dict(file=path.name,status="running",name=case["name"],seed=case.get("seed",seed),split=case.get("split","probe"),rep=case.get("rep",1))
            db["trials"].append(trial)
            try:
                _,info=env.reset(seed=trial["seed"])
                s=info["state"]
                stable=0
                for _ in range(240):
                    *_,info=env.step(np.zeros(16,dtype=np.int64))
                    s=info["state"]
                    stable=stable+1 if s["grounded"] and not s["blocked"] and not s["dialogue"] and not s["held"] and abs(s["vx"])<1e-5 and s["dt"]>0.016 else 0
                    if stable>=15:break
                if stable<15 or s["skull"]!="Skul" or s["items"] or any(s["traits"]) or s["chapter"]!="Chapter1" or s["taken"]:
                    raise RuntimeError(str({k:s[k] for k in ("skull","items","chapter","taken","blocked","map")}))
                trial.update(map=s["map"],frame=s["frame"],x=s["x"],y=s["y"])
                with gzip.open(path,"xt",compresslevel=2,encoding="utf8") as fp:
                    def put(row):
                        try:data=json.dumps(row,allow_nan=False,separators=(",",":"))
                        except ValueError:data=json.dumps(clean(row),allow_nan=False,separators=(",",":"))
                        fp.write(data+"\n")
                    put(dict(i=0,case=case,config=asdict(cfg),s=s,a=0,request=0))
                    for i,a in enumerate(case["keys"],1):
                        vec=np.array(buttons(a),dtype=np.int64)
                        assert button_mask(vec)==wire(a)
                        _,_,term,trunc,info=env.step(vec)
                        s=info["state"]
                        put(dict(i=i,a=a,request=wire(a),s=s))
                        if term or trunc:break
                    trial.update(n=i,hp=s["hp"],damage=s["damage"],taken=s["taken"],status="complete" if i==len(case["keys"]) else "early")
                    print(index,case["name"],s["map"],s["damage"],s["taken"],flush=True)
            except Exception as exc:
                trial.update(status="failed",error=str(exc));raise
            finally:
                if path.exists():trial["sha256"]=digest(path)
                save()
    finally:
        try:sess.close()
        finally:
            db.update(exit=time.strftime("%Y-%m-%dT%H:%M:%S%z"),save_unchanged=sess.save_unchanged,matched=before==profile_hashes(),game_exited=not running(),removed=not sess.bridge.exists())
            save()
            print("exit",db["matched"],db["game_exited"],db["removed"],flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--seed",type=int,default=12345)
    a=parser.parse_args()
    run(a.plan,a.output,a.seed)
