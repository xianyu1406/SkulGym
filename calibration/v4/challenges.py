"""New open-loop engine checks with no policy decisions or actor training."""
from probes import strikes, save

def tests(seed,bias):
    rows=[]
    def put(n,extra,tag):
        rows.append(dict(name=f"{tag}_{n}",keys=[2]*n+extra,seed=seed,scene="combat",rep=1,split="calibration"))
    for n in (17,22,30,35,41,48):
        put(n+bias,[9]+[0]*162,"one")
    for n in (18,27,33,41,48,52):put(n+bias,strikes(195,10+bias),"repeat")
    for n in (36,39,42,49,52):put(n+bias,[0]*130,"stop")
    for age in (12,13,14,15):
        a=[0]*10+[1]*(19+bias)+[2]
        put(51,a+[0]*(104-age-len(a)-51)+[6]+[0]*39,f"evade{age}")
    for at in (91,92,93,94,95,105,106):
        put(51,[0]*(at-52)+[9]+[0]*48,f"simultaneous{at}")
    return rows
if __name__=="__main__":
    save("check",tests(59,0))
    save("confirm",tests(134,1))
