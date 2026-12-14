"""Legal player-only interventions. Nothing in this file schedules an enemy action."""
from pathlib import Path
import json

def strikes(n,period=12,start=0,button=9):
    return [button if i>=start and (i-start)%period==0 else 0 for i in range(n)]

def probe():
    rows=[]
    def add(name,keys,rep=1,seed=13791):
        for r in range(rep):
            rows.append(dict(name=name,keys=keys,rep=r+1,scene="combat",seed=seed,split="development"))
    for n in (19,26,32,38,41,44,49,54):
        add(f"combo{n}",[2]*n+strikes(225),2 if n in (26,38,44) else 1)
    for n in (19,23,29,35,38,39,40,42,47,50,53,56):
        add(f"wait{n}",[2]*n+[0]*176)
    for n in (20,25,32,38,44):
        add(f"tap{n}",[2]*n+[9]+[0]*180)
    for n in (41,45,49,52):
        add(f"cross{n}",[2]*n+[1]*7+strikes(190))
    for n in (36,43,51):
        add(f"late{n}",[2]*n+[0]*34+strikes(174))
    for key in (0,3,6,9):
        for age in (12,13,14,15):
            p=[2]*51+[0]*10+[1]*20+[2]
            p+=[0]*(104-age-len(p))+[6]+[0]*6+[key]+[0]*48
            add(f"guard{key}_{age}",p)
    return rows

def save(name,rows):
    p=Path(__file__).resolve().parents[2]/"configs/v4"/(name+".json")
    p.write_text(json.dumps(rows,separators=(",",":")),encoding="utf8",newline="\n")
    print(name,len(rows))

if __name__=="__main__":save("probe",probe())
