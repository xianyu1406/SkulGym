"""Select common, not per-trajectory, speeds using development cases only."""
from itertools import product
from analyze import OUT,CFG,extract,simulate,source,write,read,score
import numpy as np

def run():
    trials=list(source("probe"))+list(source("check"))
    true=[extract(t[2])[0] for t in trials]
    configs=[t[1] for t in trials]
    results=[]
    for x,y,reach,wake in product((51,53,55),(52,54,55,57),(1510,1540,1560),(32,33)):
        params=dict(speed=x,speed2=y,reach=reach,wake_wait=wake)
        st=simulate(configs,"cpu",override=params)
        errors=[];counts={}
        for key,col in [("cast",16),("touch",17),("hurt",19),("evade",18)]:
            tp=fn=fp=0
            for j,c in enumerate(configs):
                jj,kk=np.nonzero(st[j,:len(c["keys"]),[col,col+11]])
                pred=list(zip((kk+1).tolist(),jj.tolist()))
                r=score(true[j][key],pred)
                tp+=r["tp"];fn+=r["fn"];fp+=r["fp"]
                errors.extend(r["dt"])
            counts[key]=[tp,fn,fp]
        loss=sum(w*(counts[k][1]+counts[k][2]) for w,k in zip((2,1,2,2),counts,strict=True))+.1*sum(errors)
        results.append(dict(values=params,counts=counts,loss=loss))
    winner=min(results,key=lambda x:x["loss"])
    write(OUT/"calibration-grid.json",results)
    write(CFG/"physics.json",read(CFG/"physics.json")|winner["values"])
    print(winner)
if __name__=="__main__":run()
